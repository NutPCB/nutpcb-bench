"""Rebuild the separate, unscored source pilot. See reports/source_pilot.md."""
import argparse
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
from importlib import import_module
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import xml.etree.ElementTree as ET
from zipfile import ZipFile, ZIP_DEFLATED

import requests

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from openpcb.judge import evaluate_board, extract_reference_manifest
from openpcb.kicad_runner import inspect_board_pcbnew, strip_tracks_for_routing
from openpcb.versions import KICAD_IMAGE, KICAD_VERSION_PIN

BANK = ROOT / "data/source_pilot"


def dump(path, value):
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n", encoding="utf8")


def container(work, *command):
    subprocess.run(["docker", "run", "--rm", "--platform", "linux/amd64", "--network=none",
                    "-v", f"{work}:/work", KICAD_IMAGE, *command], check=True, timeout=180)


def get_project(item, dest, local):
    repo, rev = item["repository"], item["commit"]
    for path, digest in item["files"].items():
        if local:
            raw = (local / repo.split("/")[-1] / path).read_bytes()
        else:
            url = f"https://raw.githubusercontent.com/{repo}/{rev}/{path}"
            r = requests.get(url, timeout=45)
            r.raise_for_status()
            raw = r.content
        if sha256(raw).hexdigest() != digest:
            raise ValueError(f"Source mismatch: {repo} {path}")
        (dest / Path(path).name).write_bytes(raw)


def split_project(folder, project, root):
    """Preserve all shared libraries but give KiCad exactly one board per import."""
    archive = folder / (project["project"] + ".epro")
    with ZipFile(archive) as z:
        # Repacking can change timestamps and compression while preserving every member.
        if sha256(archive.read_bytes()).hexdigest() != project["archive_sha256"]:
            files = {k: sha256(z.read(k)).hexdigest() for k in z.namelist()}
            digest = sha256(json.dumps(files, sort_keys=True).encode()).hexdigest()
            if len(files) != len(z.namelist()) or digest != project["contents_sha256"]:
                raise ValueError(f"Different export for {archive.name}. Review and re-pin separately.")
        info = json.loads(z.read("project.json"))
        for row in project["boards"]:
            sid = row["id"]
            pcb, sch = row["pcb_uuid"], row["schematic_uuid"]
            board = info["boards"][row["name"]]
            if board["pcb"] != pcb or board["schematic"] != sch:
                raise ValueError(sid)
            part = dict(info, boards={row["name"]: board}, pcbs={pcb: info["pcbs"][pcb]},
                        schematics={sch: info["schematics"][sch]})
            (root / sid).mkdir()
            with ZipFile(root / sid / f"{sid}.epro", "w", ZIP_DEFLATED) as out:
                out.writestr("project.json", json.dumps(part, ensure_ascii=False))
                for name in z.namelist():
                    if name == "project.json":
                        continue
                    if name.startswith("PCB/") and name != f"PCB/{pcb}.epcb":
                        continue
                    if name.startswith("SHEET/") and not name.startswith(f"SHEET/{sch}/"):
                        continue
                    out.writestr(name, z.read(name))


CONVERT = """
from pathlib import Path
import pcbnew
for f in sorted(Path('/work').glob('*/*.epro')):
    board = pcbnew.LoadBoard(str(f), pcbnew.PCB_IO_MGR.EASYEDAPRO)
    if not board or not pcbnew.SaveBoard(str(f.with_suffix('.kicad_pcb')), board):
        raise RuntimeError(f.name)
"""


def pin_groups(triples):
    # Keep pin identity even for unconnected pins. Only a singleton NC label can vary.
    groups = defaultdict(set)
    for ref, pin, name in triples:
        if name:
            groups[name].add((ref, pin))
    return {(None if name.startswith("unconnected-") and len(pins) == 1 else name,
             frozenset(pins)) for name, pins in groups.items()}


def check_pins(pcb):
    container(pcb.parent, "kicad-cli", "sch", "export", "netlist", "--format", "kicadxml",
              "-o", "/work/nets.xml", f"/work/{pcb.stem}.kicad_sch")
    nets = ET.parse(pcb.parent / "nets.xml").findall("./nets/net")
    sch = pin_groups((node.attrib["ref"], node.attrib["pin"], net.attrib["name"])
                     for net in nets for node in net.findall("node"))
    geom = inspect_board_pcbnew(pcb)
    layout = pin_groups((p["ref"], str(p["pad"]), p["net_name"]) for p in geom["pads"])
    return bool(sch) and layout == sch, geom


def inspect_candidate(row, item, work):
    sid = row["sample_id"]
    pcb = work / row["pcb_path"]
    fields = ("load_ok", "scope_valid", "edge_cuts_segments", "dsn_export_ok", "drc_ok",
              "drc_errors", "drc_warnings", "drc_unconnected", "complexity_tier",
              "copper_layers", "footprint_count", "routable_net_count")
    result = {"id": sid, **{k: row.get(k) for k in fields}, "pin_parity": None}
    if item:
        for key in ("sch_netlist_ok", "ref_jaccard", "net_overlap_ratio"):
            result[key] = row.get(key)
    if not row["load_ok"] or not row["drc_ok"]:
        raise RuntimeError(f"Incomplete audit of {sid}")
    if not item or not row["sch_netlist_ok"]:
        return result, None
    result["pin_parity"], geom = check_pins(pcb)
    if not row["reference_drc_clean"]:
        return result, None
    if min(row["ref_jaccard"] or 0, row["net_overlap_ratio"] or 0) < 0.8:
        return result, None
    if not result["pin_parity"] or not item.get("license"):
        return result, None

    manifest = extract_reference_manifest(geom)
    verdict = evaluate_board(pcb, sid, fab_tier="economy", reference_manifest=manifest)
    result["reference_gates"] = verdict["gates"]
    if not verdict["drc_passed"]:
        return result, None
    dest = work / "tasks" / sid
    dest.mkdir(parents=True)
    target = dest / pcb.name
    if not strip_tracks_for_routing(pcb, target)["ok"]:
        raise RuntimeError(f"Strip failed for {sid}")
    # Preserve the upstream project rules even if pcbnew wrote fresh defaults.
    for path in item["files"]:
        if not path.endswith(".kicad_pcb"):
            shutil.copyfile(pcb.parent / Path(path).name, dest / Path(path).name)
    stripped = inspect_board_pcbnew(target)
    if stripped["track_count"] or stripped["via_count"] or extract_reference_manifest(stripped) != manifest:
        raise RuntimeError(f"Invalid routing input for {sid}")
    dump(dest / "reference.json", manifest)
    return result, dict(id=sid, source="awesome-kicad-projects", repository=item["repository"],
                        commit=item["commit"], license=item["license"], category=item["category"],
                        difficulty=row["complexity_tier"], fab_tier="economy", track="routing_only",
                        electrical_spec=None, ranked=False, pcb=f"tasks/{sid}/{pcb.name}",
                        reference_manifest=f"tasks/{sid}/reference.json")


def rebuild(work, args):
    sources = json.loads((BANK / "sources.json").read_text())
    native = {i["id"]: i for i in sources["awesome"]}
    root = work / "inputs"
    root.mkdir()

    def fetch(item):
        dest = root / item["id"]
        dest.mkdir()
        get_project(item, dest, args.local)

    with ThreadPoolExecutor(max_workers=4) as pool:
        list(pool.map(fetch, native.values()))
    if args.epro:
        for project in sources["nuedc"]:
            split_project(args.epro, project, root)
        container(root, "python3", "-c", CONVERT)
    samples = [dict(sample_id=f.stem, pcb_path=str(f),
                    schematic_path=str(f.with_suffix(".kicad_sch")) if f.stem in native else None)
               for f in sorted(root.glob("*/*.kicad_pcb"))]
    audit = import_module("scripts.01_data_funnel_audit")
    audit.ROOT, audit.SAMPLES_DIR = work, root
    rows, tasks = [], []
    for row in audit.run_batch_kicad_audit(samples):
        result, task = inspect_candidate(row, native.get(row["sample_id"]), work)
        result["admitted"] = task is not None
        rows.append(result)
        if task:
            tasks.append(task)
        print(result["id"], "errors", result["drc_errors"], "admitted", result["admitted"])
    dump(work / "screening.json", dict(kicad=KICAD_VERSION_PIN, image=KICAD_IMAGE, boards=rows))
    dump(work / "tasks.json", tasks)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--local", type=Path, help="use local repo directories instead of GitHub")
    parser.add_argument("--epro", type=Path, help="also screen pinned local C.epro and G.epro")
    args = parser.parse_args()
    base = ROOT / "data/samples"
    base.mkdir(exist_ok=True)
    work = Path(tempfile.mkdtemp(prefix="source-pilot-", dir=base))
    print("Local run directory", work, flush=True)
    rebuild(work, args)


if __name__ == "__main__":
    main()

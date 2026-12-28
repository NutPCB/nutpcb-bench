#!/usr/bin/env python3
"""Build public routing inputs from pinned Git objects. No upstream designs are bundled."""
import argparse
import hashlib
import io
import json
import math
import re
import uuid
import shutil
import subprocess
import sys
import tarfile
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from openpcb.judge import (
    evaluate_board, extract_reference_manifest, extract_reference_manifest_v04,
    manifest_canonical_sha256,
)
from openpcb.kicad_runner import inspect_board_pcbnew
from openpcb.task_contract import (
    attach_task_card, build_task_contract, read_project_rules, sync_candidate_kicad_pro,
)
from openpcb.routers import run_freerouting, verify_freerouting_binary
from openpcb.versions import FREEROUTING_VERSION, JUDGE_VERSION, KICAD_IMAGE

CATALOG = ROOT / 'docs/data/routing-tasks.json'
FROZEN_ORACLE_COMMIT = '172bc1c4d3f44321c0aba285cdbe02d60da74064'
BUDGET = dict(timeout_s=45, max_passes=15, threads=1)


def digest(data):
    return hashlib.sha256(data).hexdigest()


def manifest_bytes(manifest):
    return json.dumps(manifest, ensure_ascii=False, sort_keys=True, separators=(',', ':'),
                      allow_nan=False).encode()


def require(ok, message):
    if not ok:
        raise ValueError(message)


def judge(board, entry, reference):
    v = evaluate_board(board, task_id=entry['id'], task_version='routing-v1',
                       reference_manifest=reference, fab_tier=entry['fab_tier'],
                       schematic_parity=True)
    d = v['drc_summary']
    require(d['ok'] and d['schematic_parity_checked'], 'DRC or schematic check unavailable')
    return dict(l1=v['layers']['L1_integrity'], l2=v['layers']['L2_factory_drc'],
                l3=v['layers']['L3_electrical_proxy'], l4=v['layers']['L4_hardware_spot_check'],
                raw_drc=v['kicad_raw_drc_passed'], hard=v['drc_passed'],
                errors=d['error_count'], opens=d['unconnected_count'],
                parity_errors=d['schematic_parity_error_count'],
                parity_warnings=d['schematic_parity_warning_count'],
                failures=sorted({f['rule_id'] for f in v['findings'] if f['status'] == 'FAIL'}))


def frozen_oracle(board, entry, reference):
    """Replay the exact v0.3.3 source used by the frozen routing catalog."""
    paths = ('openpcb', 'data/frozen_bom_snapshot_v0.json', 'scripts/09_routing_tasks.py')
    archive = subprocess.run(
        ['git', '-C', str(ROOT), 'archive', FROZEN_ORACLE_COMMIT, *paths],
        capture_output=True, check=False,
    )
    require(archive.returncode == 0, f'Frozen oracle source unavailable. Fetch history containing {FROZEN_ORACLE_COMMIT}.')
    with tempfile.TemporaryDirectory(prefix='nutpcb-frozen-oracle-') as tmp:
        with tarfile.open(fileobj=io.BytesIO(archive.stdout), mode='r:') as tree:
            tree.extractall(tmp, filter='data')
        code = """
import json
import runpy
import sys
from pathlib import Path
board, entry, reference = json.load(sys.stdin)
module = runpy.run_path('scripts/09_routing_tasks.py')
print(json.dumps(module['judge'](Path(board), entry, reference)))
"""
        result = subprocess.run([sys.executable, '-c', code], cwd=tmp, check=True,
                                input=json.dumps([str(board.resolve()), entry, reference]),
                                text=True, stdout=subprocess.PIPE)
        return json.loads(result.stdout)


def calibrate(board, entry, reference, initial_opens, out):
    """Use the original project name for the final independent DRC and parity check."""
    binary = verify_freerouting_binary()
    result = run_freerouting(board, out / 'router', **BUDGET)
    summary = dict(router=FREEROUTING_VERSION, binary_sha256=binary, **BUDGET,
                   status=result['status'], route_seconds=result.get('route_elapsed_s'),
                   initial_opens=initial_opens, opens=None, connected_fraction=None,
                   raw_drc=None, hard=None, length_mm=None, vias=None)
    if result['status'] != 'OK':
        return summary
    dest = out / 'scored'
    dest.mkdir()
    for f in board.parent.iterdir():
        if f.suffix in {'.kicad_sch', '.kicad_dru', '.kicad_pro'}:
            shutil.copyfile(f, dest / f.name)
    routed = dest / board.name
    shutil.copyfile(result['routed_pcb'], routed)
    summary.update(judge(routed, entry, reference))
    g = inspect_board_pcbnew(routed)
    summary.update(connected_fraction=round(1 - summary['opens'] / initial_opens, 6),
                   length_mm=round(sum(t['length_mm'] if t['is_arc'] else
                                       math.hypot(t['x2']-t['x1'], t['y2']-t['y1'])
                                       for t in g['tracks']), 3),
                   vias=g['via_count'], routed_sha256=digest(routed.read_bytes()))
    return summary


# Use fixed file paths inside a network-disabled, pinned KiCad container.
# Preserve rule areas, footprints, pad copper, placement, outline and netlist.
STRIP = """
import pcbnew, sys
def removable(board):
    cu = set(board.GetEnabledLayers().CuStack())
    return (list(board.GetTracks()) +
            [z for z in board.Zones() if not z.GetIsRuleArea()] +
            [d for d in board.GetDrawings() if d.GetLayer() in cu])
b = pcbnew.LoadBoard('/input/' + sys.argv[1])
for item in removable(b):
    b.Remove(item)
dst = '/output/' + sys.argv[1]
if not pcbnew.SaveBoard(dst, b):
    raise RuntimeError('Strip failed or copper routing remains')
"""


def stabilize_ids(original, saved):
    """KiCad 9 adds missing property UUIDs when importing legacy designs.

    Only touch newly created standalone UUID declarations. Never rewrite source
    identifiers, net names, paths or referenced IDs. Fail on ambiguous reuse.
    """
    pattern = re.compile(r'(?m)^\s*\(uuid "([0-9a-f-]{36})"\)$')
    seed = digest(original)
    source = original.decode().lower()
    def replace(match):
        old = match[1]
        if old in source:
            return match[0]
        require(saved.count(old) == 1, 'Referenced generated UUID')
        new = str(uuid.uuid5(uuid.NAMESPACE_URL, f'openpcb/{seed}/{match.start()}'))
        require(new not in saved, 'UUID collision')
        return match[0].replace(old, new)
    return pattern.sub(replace, saved)


def strip(original, destination):
    destination.mkdir(parents=True, exist_ok=False)
    for f in original.parent.iterdir():
        if f.suffix in {'.kicad_sch', '.kicad_pro', '.kicad_dru'}:
            shutil.copyfile(f, destination / f.name)
    subprocess.run(['docker', 'run', '--rm', '--network=none', '--platform', 'linux/amd64',
                    '-v', f'{original.parent.resolve()}:/input:ro',
                    '-v', f'{destination.resolve()}:/output', KICAD_IMAGE,
                    'python3', '-c', STRIP, original.name], check=True, timeout=120, stdout=subprocess.DEVNULL)
    board = destination / original.name
    board.write_bytes(stabilize_ids(original.read_bytes(), board.read_text(encoding="utf-8")).encode())
    return board


def fetch_source_commit(entry, cache):
    """Ensure the pinned upstream commit exists in the bare object cache."""
    commit = entry['commit']
    database = cache / commit
    database.mkdir(parents=True, exist_ok=True)

    def git(*args, **kwargs):
        return subprocess.run(['git', '-C', database, *args], check=True, **kwargs)

    if not (database / 'HEAD').exists():
        git('init', '-q', '--bare')
    if subprocess.run(['git', '-C', database, 'cat-file', '-e', commit],
                      stderr=subprocess.DEVNULL).returncode:
        for attempt in range(3):
            try:
                git('fetch', '--quiet', '--no-tags', '--depth=1', entry['url'], commit, timeout=120)
                break
            except (subprocess.CalledProcessError, subprocess.TimeoutExpired):
                if attempt == 2:
                    raise
                time.sleep(2 ** attempt)
    require(git('rev-parse', commit + '^{commit}', stdout=subprocess.PIPE).stdout.decode().strip()
            == commit, 'Source commit mismatch')
    return database


def materialize(entry, cache, folder):
    """Read only listed files from Git objects, never from a mutable checkout."""
    database = fetch_source_commit(entry, cache)
    commit = entry['commit']
    folder.mkdir(parents=True, exist_ok=False)
    board = Path(entry['pcb'])
    for rel, expected in entry['files'].items():
        payload = subprocess.check_output(['git', '-C', database, 'cat-file', 'blob', commit + ':' + rel])
        require(digest(payload) == expected, 'SHA-256 mismatch: ' + rel)
        if rel != entry['license_path']:
            require(Path(rel).parent == board.parent, 'Unexpected project directory')
            (folder / Path(rel).name).write_bytes(payload)
    require(entry['license_path'] in entry['files'] and entry['pcb'] in entry['files']
            and (folder / board.with_suffix('.kicad_sch').name).is_file(), 'Incomplete pin set')
    return folder / board.name


def verify_strip(board, reference, entry):
    # Reopen the written file in a fresh process. KiCad keeps per-process state.
    check = STRIP.split("b = pcbnew.LoadBoard")[0] + """
b = pcbnew.LoadBoard('/input/' + sys.argv[1])
if removable(b):
    raise RuntimeError('Residual tracks, vias, zones or copper drawings')
"""
    subprocess.run(['docker', 'run', '--rm', '--network=none', '--platform', 'linux/amd64',
                    '-v', f'{board.parent.resolve()}:/input:ro', KICAD_IMAGE,
                    'python3', '-c', check, board.name], check=True, timeout=120)
    geom = inspect_board_pcbnew(board)
    require(geom['load_ok'] and not geom['tracks'] and not geom['vias']
            and all(z['is_keepout'] for z in geom['zones']), 'Residual copper')
    require(extract_reference_manifest(geom) == reference, 'Layout or netlist changed')
    result = judge(board, entry, reference)
    require(result['errors'] == result['parity_errors'] == 0 and result['opens'] > 0
            and set(result['failures']) <= {'L1_NET_DISCONNECTED', 'L2_DRC_UNCONNECTED'},
            'Fixed geometry or schematic failure: ' + str(result))
    return result['opens']


def prepare(entry, work, route=False):
    require(re.fullmatch(r'[a-z0-9-]+', entry['id']) is not None, 'Invalid id')
    require(re.fullmatch(r'[0-9a-f]{40}', entry['commit']) is not None, 'Invalid commit')
    require(re.fullmatch(r'https://github.com/[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+', entry['url'])
            is not None, 'Invalid GitHub project')
    for key in ['manifest_sha256', 'stripped_sha256']:
        require(re.fullmatch('[0-9a-f]{64}', entry[key]) is not None, 'Invalid digest')
    base = work / entry['id']
    base.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=base) as tmp:
        tmp = Path(tmp)
        original = materialize(entry, work / 'git', tmp / 'source')
        manifest = extract_reference_manifest(original)
        require(digest(manifest_bytes(manifest)) == entry['manifest_sha256'], 'Manifest mismatch')
        oracle = frozen_oracle(original, entry, manifest)
        require(oracle['parity_errors'] == 0 and oracle == entry['oracle'], 'Oracle drift')
        board = strip(original, tmp / 'unrouted')
        require(digest(board.read_bytes()) == entry['stripped_sha256'], 'Stripped board drift')
        opens = verify_strip(board, manifest, entry)
        require(opens == entry['opens'], 'Unexpected initial opens')
        (board.parent / 'reference.json').write_bytes(manifest_bytes(manifest))
        # Candidate-side project receives the same strict DRC severities and tier defaults the
        # judge applies before scoring, without relaxing any explicit original project rule.
        original_rules = read_project_rules(board.with_suffix('.kicad_pro'))
        sync_candidate_kicad_pro(board.with_suffix('.kicad_pro'), entry['fab_tier'])
        manifest_v04 = extract_reference_manifest_v04(board)
        pads = sum(len(fp['pads']) for fp in manifest_v04['footprint_geometry'].values())
        task_json = build_task_contract(
            task_id=entry['id'], board_path=board, fab_tier=entry['fab_tier'],
            reference_pad_count=pads,
            reference_sha256=manifest_canonical_sha256(manifest_v04),
            input_sha256=entry['stripped_sha256'],
            project_rules=original_rules,
        )
        attach_task_card(task_json, entry)
        (board.parent / 'task.json').write_bytes(
            (json.dumps(task_json, ensure_ascii=False, indent=2) + '\n').encode()
        )
        result = dict(id=entry['id'], opens=opens, oracle=oracle)
        if route:
            result['calibration'] = calibrate(board, entry, manifest, opens, tmp)
        # Check that routing didn't touch the original input. Exclude volatile
        # DRC timestamps, lock files and local editor state from the puzzle.
        require(digest(board.read_bytes()) == entry['stripped_sha256'], 'Puzzle modified')
        for f in board.parent.iterdir():
            if f.name not in {'reference.json', 'task.json'} and f.suffix not in {
                    '.kicad_pcb', '.kicad_pro', '.kicad_sch', '.kicad_dru'}:
                f.unlink()
        # Export only the local puzzle and project siblings. Never ship an upstream PCB.
        dest = base / entry['stripped_sha256']
        if dest.exists():
            require({f.name:digest(f.read_bytes()) for f in dest.iterdir()} ==
                    {f.name:digest(f.read_bytes()) for f in board.parent.iterdir()},
                    'Local puzzle differs; use a new work directory')
        else:
            board.parent.rename(dest)
        result['directory'] = str(dest)
        return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('ids', nargs='*', help='default: all tasks')
    parser.add_argument('--work', type=Path, default=ROOT/'data/samples/phase2')
    parser.add_argument('--calibrate', action='store_true')
    args = parser.parse_args()
    catalog = json.loads(CATALOG.read_bytes())
    require(catalog['judge'] == JUDGE_VERSION and catalog['image'] == KICAD_IMAGE, 'Version drift')
    by_id = {e['id']: e for e in catalog['tasks']}
    for task in args.ids or by_id:
        print(json.dumps(prepare(by_id[task], args.work.resolve(), args.calibrate)), flush=True)


if __name__ == '__main__':
    main()

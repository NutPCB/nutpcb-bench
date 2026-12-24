#!/usr/bin/env python3
"""Build the static hero render of a real routing-task board from verified source files.

The board and its project files are read from pinned Git objects, never from a
mutable checkout, and exported inside the pinned KiCad image. Only the recolored
2D SVG is written to docs/assets/img/; no upstream design is stored in this repo.
Building requires Docker and Shapely; `--check` runs on the standard library alone.
"""
import argparse
import html
import importlib.util
import json
import re
import shutil
import subprocess
import sys
import math
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from openpcb.versions import KICAD_IMAGE

CATALOG = ROOT / 'docs/data/routing-tasks.json'
DEFAULT_TASK = 'drum-io'
LAYERS = ['F.Cu', 'B.Cu', 'Edge.Cuts']
OUT = ROOT / 'docs/assets/img/hero-board.svg'


def layer_file(folder, task, layer):
    stem = Path(task['pcb']).stem
    return folder / f'{stem}-{layer.replace(".", "_")}.svg'


def export_layers(task, work):
    """Materialize the original board and export one SVG per layer with kicad-cli."""
    spec = importlib.util.spec_from_file_location('routing_tasks', ROOT / 'scripts/09_routing_tasks.py')
    routing = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(routing)
    source = routing.materialize(task, work / 'git', work / 'source')
    out = work / 'layers'
    out.mkdir(parents=True, exist_ok=True)
    for layer in LAYERS:
        subprocess.run([
            'docker', 'run', '--rm', '--network=none', '--platform', 'linux/amd64',
            '-v', f'{source.parent.resolve()}:/in:ro',
            '-v', f'{out.resolve()}:/out',
            KICAD_IMAGE,
            'kicad-cli', 'pcb', 'export', 'svg', '--mode-single',
            '--fit-page-to-board', '--exclude-drawing-sheet',
            '-l', layer, '-o', f'/out/{source.stem}-{layer.replace(".", "_")}.svg',
            f'/in/{source.name}',
        ], check=True, timeout=180, stdout=subprocess.DEVNULL)
    return out


# Recolor plan: dark substrate, F.Cu green, B.Cu copper, holes dark, outline pale.
STYLE = {
    'F.Cu': {'#C83434': 'fc', '#FFFFFF': 'hole'},
    'B.Cu': {'#4D7FC4': 'bc', '#FFFFFF': 'hole'},
    'Edge.Cuts': {'#D0D2CD': 'edge', '#000000': 'hole'},
}

ELEMENT = re.compile(r'<(path|circle|ellipse|rect|polygon|polyline|line)\b([^>]*?)/?>', re.S)
ATTR = re.compile(r'([a-zA-Z:-]+)="([^"]*)"')
COLOR = re.compile(r'#[0-9A-Fa-f]{6}')


def parse_style(s):
    out = {}
    for part in (s or '').split(';'):
        if ':' in part:
            k, v = part.split(':', 1)
            out[k.strip()] = v.strip()
    return out


def num(v, places=3):
    try:
        f = float(v)
    except (TypeError, ValueError):
        return v
    s = f'{f:.{places}f}'.rstrip('0').rstrip('.')
    return s if s not in ('', '-0') else '0'


def round_numbers(text):
    return re.sub(r'-?\d+\.\d+', lambda m: num(m.group(0), 2), text)


def extract_layer(path, layer):
    """Return leaf drawables with inherited fill/stroke resolved to a class."""
    raw = path.read_text(encoding='utf-8')
    mapping = STYLE[layer]
    out = []
    # Stack-based walk keeps inherited style for elements nested in <g>.
    tokens = re.finditer(r'<(/?)(g|path|circle|ellipse|rect|polygon|polyline|line|text)\b([^>]*)>', raw, re.S)
    stack = [('', {})]
    for m in tokens:
        closing, tag, attrs = m.group(1), m.group(2), m.group(3)
        if tag == 'g':
            if closing:
                if len(stack) > 1:
                    stack.pop()
                continue
            sm = ATTR.search(attrs)
            style = parse_style(sm.group(2) if sm and sm.group(1) == 'style' else '')
            parent = stack[-1][1]
            merged = {**parent, **style}
            if 'transform' in attrs:
                t = ATTR.search(attrs[attrs.find('transform'):])
                if t and t.group(1) == 'transform' and t.group(2).strip() not in ('translate(0 0) scale(1 1)',):
                    # Preserve non-identity group transforms by wrapping later; kicad text uses rotate().
                    merged = {**merged, '_transform': t.group(2)}
            stack.append((tag, merged))
            continue
        if tag == 'text' or closing:
            continue
        own = dict(ATTR.findall(attrs))
        style = {**stack[-1][1], **parse_style(own.get('style', ''))}
        if tag == 'path' and 'd' not in own:
            continue
        fill = style.get('fill', 'none')
        stroke = style.get('stroke', 'none')
        color = None
        for candidate in (stroke, fill):
            if candidate in mapping:
                color = candidate
                break
        if not color:
            # Elements with unlisted colors are not part of the visible copper/outline plot.
            continue
        cls = mapping[color]
        keep = []
        for k in ('d', 'cx', 'cy', 'r', 'rx', 'ry', 'x', 'y', 'width', 'height', 'points', 'x1', 'y1', 'x2', 'y2', 'fill-rule', 'transform'):
            if k in own:
                keep.append(f'{k}="{round_numbers(own[k])}"')
        stroke_w = style.get('stroke-width')
        if stroke and color == stroke and stroke_w:
            keep.append(f'stroke-width="{num(stroke_w, 3)}"')
        if not keep:
            continue
        out.append(f'<{tag} class="{cls}" {" ".join(keep)}/>')
    return out


def outline_paths(edge_elements):
    ds = []
    for el in edge_elements:
        m = re.search(r'class="edge"[^>]*\sd="([^"]+)"', el)
        if m:
            ds.append(m.group(1))
    if not ds:
        raise ValueError('Board outline path not found')
    return ds


def path_points(d):
    """Collect M/L/A endpoints (arc flags are not coordinates)."""
    pts = []
    tokens = re.findall(r'[MLHVCSQTAZmlhvcsqtaz]|-?\d+(?:\.\d+)?', d)
    i = 0
    cmd = None
    cur = [0.0, 0.0]
    while i < len(tokens):
        t = tokens[i]
        if t.isalpha():
            cmd = t
            i += 1
            if cmd.upper() == 'Z':
                continue
        u = cmd.upper()
        if u in ('M', 'L', 'T'):
            x, y = float(tokens[i]), float(tokens[i + 1]); i += 2
            cur = [x, y]; pts.append(tuple(cur))
            if u == 'M': cmd = 'L' if cmd == 'M' else 'l'
        elif u == 'H':
            cur[0] = float(tokens[i]); i += 1; pts.append(tuple(cur))
        elif u == 'V':
            cur[1] = float(tokens[i]); i += 1; pts.append(tuple(cur))
        elif u == 'A':
            rx, ry, rot, large, sweep = (float(tokens[i + j]) for j in range(5))
            x, y = float(tokens[i + 5]), float(tokens[i + 6]); i += 7
            pts.extend(sample_arc(cur, rx, ry, rot, large, sweep, x, y)[1:])
            cur = [x, y]
        elif u == 'C':
            x, y = float(tokens[i + 4]), float(tokens[i + 5]); i += 6
            cur = [x, y]; pts.append(tuple(cur))
        elif u == 'S' or u == 'Q':
            x, y = float(tokens[i + 2]), float(tokens[i + 3]); i += 4
            cur = [x, y]; pts.append(tuple(cur))
        else:
            raise ValueError('Unsupported path command: ' + str(cmd))
    return [(round(x, 3), round(y, 3)) for x, y in pts]


def sample_arc(p0, rx, ry, rot, large, sweep, x, y, steps=18):
    """Flatten an SVG elliptical arc into line points (edge cuts use circular corners)."""
    if rx == 0 or ry == 0:
        return [tuple(p0), (x, y)]
    phi = math.radians(rot)
    dx, dy = (p0[0] - x) / 2, (p0[1] - y) / 2
    x1 = math.cos(phi) * dx + math.sin(phi) * dy
    y1 = -math.sin(phi) * dx + math.cos(phi) * dy
    rx, ry = abs(rx), abs(ry)
    lam = x1 * x1 / (rx * rx) + y1 * y1 / (ry * ry)
    if lam > 1:
        rx *= math.sqrt(lam); ry *= math.sqrt(lam)
    num = max(0.0, rx * rx * ry * ry - rx * rx * y1 * y1 - ry * ry * x1 * x1)
    den = rx * rx * y1 * y1 + ry * ry * x1 * x1
    coef = math.sqrt(num / den) if den else 0.0
    if bool(large) == bool(sweep):
        coef = -coef
    cx1, cy1 = coef * rx * y1 / ry, -coef * ry * x1 / rx
    cx = math.cos(phi) * cx1 - math.sin(phi) * cy1 + (p0[0] + x) / 2
    cy = math.sin(phi) * cx1 + math.cos(phi) * cy1 + (p0[1] + y) / 2
    def angle(ux, uy, vx, vy):
        dot = ux * vx + uy * vy
        mag = math.hypot(ux, uy) * math.hypot(vx, vy) or 1
        a = math.acos(max(-1.0, min(1.0, dot / mag)))
        return -a if ux * vy - uy * vx < 0 else a
    ux, uy = (x1 - cx1) / rx, (y1 - cy1) / ry
    vx, vy = (-x1 - cx1) / rx, (-y1 - cy1) / ry
    a0 = angle(1, 0, ux, uy)
    da = angle(ux, uy, vx, vy)
    if not sweep and da > 0:
        da -= 2 * math.pi
    elif sweep and da < 0:
        da += 2 * math.pi
    out = []
    for k in range(1, steps + 1):
        a = a0 + da * k / steps
        px, py = rx * math.cos(a), ry * math.sin(a)
        out.append((math.cos(phi) * px - math.sin(phi) * py + cx,
                    math.sin(phi) * px + math.cos(phi) * py + cy))
    return out


def board_outline_d(ds):
    """Node and polygonize the real Edge.Cuts linework into one closed silhouette."""
    from shapely.geometry import LineString
    from shapely.ops import polygonize, unary_union
    lines = []
    for d in ds:
        for sub in re.split(r'(?=[Mm])', d):
            if not sub.strip():
                continue
            pts = path_points(sub)
            if len(pts) >= 2:
                if sub.strip().upper().endswith('Z') and pts[0] != pts[-1]:
                    pts.append(pts[0])
                lines.append(LineString(pts))
    polygons = list(polygonize(unary_union(lines)))
    if not polygons:
        raise ValueError('Edge.Cuts linework does not form a closed board outline')
    poly = max(polygons, key=lambda p: p.area)
    def ring(coords):
        return 'M' + 'L'.join(f'{num(x, 2)},{num(y, 2)}' for x, y in coords) + 'Z'
    d = ring(list(poly.exterior.coords)[:-1])
    for interior in poly.interiors:
        d += ring(list(interior.coords)[:-1])
    return d, poly.bounds, 'evenodd' if poly.interiors else 'nonzero'


def rounded_rect_path(x, y, w, h, r):
    return (f'M{x + r},{y}H{x + w - r}Q{x + w},{y} {x + w},{y + r}V{y + h - r}'
            f'Q{x + w},{y + h} {x + w - r},{y + h}H{x + r}Q{x},{y + h} {x},{y + h - r}'
            f'V{y + r}Q{x},{y} {x + r},{y}Z')


def build_svg(layers_dir, task):
    files = {layer: layer_file(layers_dir, task, layer) for layer in LAYERS}
    for layer, f in files.items():
        if not f.is_file():
            raise FileNotFoundError(f'Missing exported layer: {f}')
    edge_parts = extract_layer(files['Edge.Cuts'], 'Edge.Cuts')
    outline, bounds, fill_rule = board_outline_d(outline_paths(edge_parts))
    x0, y0, x1, y1 = bounds
    pad = 9.0  # room for mm scale, tick labels and corner framing marks
    vx, vy, vw, vh = x0 - pad, y0 - pad, (x1 - x0) + pad * 2, (y1 - y0) + pad * 2

    parts = {layer: extract_layer(files[layer], layer) for layer in LAYERS}
    # Keep only copper geometry from the copper layers and the outline from Edge.Cuts.
    fc = [e for e in parts['F.Cu'] if 'class="fc"' in e]
    bc = [e for e in parts['B.Cu'] if 'class="bc"' in e]
    edge = [e for e in parts['Edge.Cuts'] if 'class="edge"' in e]
    # Drill holes (vias and component holes) are plotted as white discs on copper
    # layers and black discs on Edge.Cuts; render the full unique set as dark holes.
    holes, seen_holes = [], set()
    for layer in LAYERS:
        for e in parts[layer]:
            if 'class="hole"' in e and e not in seen_holes:
                seen_holes.add(e)
                holes.append(e)
    if not holes:
        raise ValueError('Exported layers carry no drill holes')

    ticks = []
    step = 10
    start_x = (int(x0 // step) + 1) * step
    while start_x < x1:
        ticks.append(f'M{num(start_x,2)},{num(y0 - 2.2,2)}V{num(y0 - 0.4,2)}')
        ticks.append(f'<text x="{num(start_x,2)}" y="{num(y0 - 3.0,2)}" text-anchor="middle">{int(start_x)}</text>')
        start_x += step
    start_y = (int(y0 // step) + 1) * step
    while start_y < y1:
        ticks.append(f'M{num(x0 - 2.2,2)},{num(start_y,2)}H{num(x0 - 0.4,2)}')
        ticks.append(f'<text x="{num(x0 - 2.8,2)}" y="{num(start_y + 1.0,2)}" text-anchor="end">{int(start_y)}</text>')
        start_y += step
    # Four corner framing marks (camera-viewfinder style, outside the board).
    fx0, fy0, fx1, fy1 = x0 - 6.5, y0 - 6.5, x1 + 6.5, y1 + 6.5
    arm = 4.2
    frame = (f'M{num(fx0,2)},{num(fy0 + arm,2)}V{num(fy0,2)}H{num(fx0 + arm,2)}'
             f'M{num(fx1 - arm,2)},{num(fy0,2)}H{num(fx1,2)}V{num(fy0 + arm,2)}'
             f'M{num(fx0,2)},{num(fy1 - arm,2)}V{num(fy1,2)}H{num(fx0 + arm,2)}'
             f'M{num(fx1 - arm,2)},{num(fy1,2)}H{num(fx1,2)}V{num(fy1 - arm,2)}')
    handle = f'M{num(fx1 + 1.2,2)},{(fy0 + fy1) / 2:.2f}H{num(fx1 + 5.5,2)}'

    style = (
        '.fc{fill:#39ff88;fill-opacity:.30;stroke:#39ff88;stroke-opacity:.92;stroke-linecap:round;stroke-linejoin:round}'
        '.bc{fill:#c97f45;fill-opacity:.58;stroke:#e09a5c;stroke-opacity:.95;stroke-linecap:round;stroke-linejoin:round}'
        '.edge{fill:none;stroke:#b7d8c3;stroke-width:.16;stroke-opacity:.9}'
        '.hole{fill:#05090b;stroke:none}'
        '.sub{fill:#07130f;stroke:none}'
        '.tick{fill:none;stroke:#6f9483;stroke-width:.14}'
        '.ticktext{fill:#8fb09f;font:2.6px ui-monospace,SFMono-Regular,Menlo,monospace}'
        '.frame{fill:none;stroke:#d98a4e;stroke-width:.22;stroke-opacity:.85}'
        '.framehand{fill:none;stroke:#d98a4e;stroke-width:.14;stroke-dasharray:1 1;opacity:.6}'
    )
    repo = task['url'].split('github.com/')[-1]
    desc = (f'2D EDA render of the original {repo} board ({task["pcb"]}) at commit {task["commit"][:12]}, '
            f'exported from pinned KiCad design files. Not a photograph of a manufactured board. '
            f'F.Cu green, B.Cu copper; layer colour changes only at through vias. License {task["license"]}.')
    body = [
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="{num(vx,2)} {num(vy,2)} {num(vw,2)} {num(vh,2)}" '
        f'data-task="{task["id"]}" role="img">',
        f'<title>{html.escape(task["en"]["title"])} — original board render</title>',
        f'<desc>{html.escape(desc)}</desc>',
        f'<style>{style}</style>',
        # Dark substrate silhouette follows the real Edge.Cuts outline.
        f'<path class="sub" fill-rule="{fill_rule}" d="{outline}"/>',
        f'<g class="layer-bc">{"".join(bc)}</g>',
        f'<g class="layer-fc">{"".join(fc)}</g>',
        f'<g class="layer-edge">{"".join(edge)}</g>',
        f'<g class="layer-hole">{"".join(holes)}</g>',
        f'<path class="tick" d="{"".join(t for t in ticks if t.startswith("M"))}"/>',
        f'<g class="ticktext">{"".join(t for t in ticks if t.startswith("<text"))}</g>',
        f'<path class="frame" d="{frame}"/><path class="framehand" d="{handle}"/>',
        '</svg>',
    ]
    return ''.join(body)


LEVEL_RANGES = {'entry': (1, 80), 'intermediate': (81, 200), 'challenge': (201, 10**9)}
SLUG = re.compile(r'^[a-z0-9]+(?:-[a-z0-9]+)*$')
HEX40 = re.compile(r'^[a-f0-9]{40}$')
GITHUB = re.compile(r'^https://github\.com/[\w.-]+/[\w.-]+$')


def check_site(catalog_path=CATALOG, root=ROOT):
    """Validate catalog IDs and that every static board reference resolves (build-time check)."""
    errors = []
    catalog = json.loads(Path(catalog_path).read_text(encoding='utf-8'))
    if catalog.get('schema') != 'routing-v1':
        errors.append('catalog schema is not routing-v1')
    tasks = catalog.get('tasks') or []
    ids = [t.get('id') for t in tasks]
    if len(set(ids)) != len(ids):
        errors.append('catalog task ids are not unique')
    counts = {k: 0 for k in LEVEL_RANGES}
    for t in tasks:
        tid = t.get('id')
        if not isinstance(tid, str) or not SLUG.match(tid):
            errors.append(f'unsafe board id: {tid!r}')
        level = t.get('level')
        pads = t.get('pads')
        if level not in LEVEL_RANGES:
            errors.append(f'{tid}: unknown level {level!r}')
        else:
            counts[level] += 1
            lo, hi = LEVEL_RANGES[level]
            if not isinstance(pads, int) or not lo <= pads <= hi:
                errors.append(f'{tid}: pads {pads!r} out of {level} range')
        for k in ('nets', 'parts', 'layers'):
            if not isinstance(t.get(k), int) or t[k] <= 0:
                errors.append(f'{tid}: invalid {k}')
        if not isinstance(t.get('url'), str) or not GITHUB.match(t['url']):
            errors.append(f'{tid}: invalid repo url')
        if not isinstance(t.get('commit'), str) or not HEX40.match(t['commit']):
            errors.append(f'{tid}: invalid commit pin')
        if not isinstance(t.get('pcb'), str) or not t['pcb'].endswith('.kicad_pcb'):
            errors.append(f'{tid}: invalid pcb path')
        if not isinstance(t.get('license'), str) or not t['license'].strip():
            errors.append(f'{tid}: missing license')
        for lang in ('zh', 'en'):
            if not isinstance((t.get(lang) or {}).get('title'), str):
                errors.append(f'{tid}: missing {lang} title')
        o = t.get('oracle') or {}
        if o.get('l1') not in ('PASS', 'FAIL') or o.get('l2') not in ('PASS', 'FAIL'):
            errors.append(f'{tid}: invalid L1/L2 oracle')
        if o.get('l3') != 'INDETERMINATE' or o.get('l4') != 'NOT_EXECUTED_IN_V0_SIM_ONLY':
            errors.append(f'{tid}: L3/L4 must stay undetermined')
        if t.get('score') is not None:
            errors.append(f'{tid}: unscored task must not carry a score')
    if len(tasks) != 9 or any(v != 3 for v in counts.values()):
        errors.append(f'catalog must hold 3 tasks per tier, got {counts}')

    docs = Path(root) / 'docs'
    bg = (docs / 'assets/js/bg-pcb.js').read_text(encoding='utf-8')
    hero_id = re.search(r"const HERO_BOARD_ID='([^']*)'", bg)
    hero_id = hero_id.group(1) if hero_id else None
    if hero_id not in ids:
        errors.append(f'hero board id {hero_id!r} not in catalog')
    if 'assets/img/hero-board-${theme}.svg' not in bg:
        errors.append('bg-pcb.js does not reference the theme-specific hero renders')
    if 'data-hero-board' not in bg:
        errors.append('bg-pcb.js does not mark the hero board')
    pages = {p.name: p.read_text(encoding='utf-8') for p in sorted(docs.glob('*.html'))}
    if 'assets/js/cursor-fx.js' not in pages.get('index.html', ''):
        errors.append('index.html does not load cursor-fx.js')
    if 'assets/js/cursor-fx.js' not in pages.get('challenges.html', ''):
        errors.append('challenges.html does not load cursor-fx.js')
    for name, raw in pages.items():
        if name in ('index.html', 'challenges.html'):
            if 'id="fx"' not in raw:
                errors.append(f'{name}: missing #fx canvas')
        elif 'cursor-fx.js' in raw or 'id="fx"' in raw:
            errors.append(f'{name}: cursor-fx must stay limited to index/challenges')

    task_id = None
    hole_count = 0
    for theme in ('light', 'dark'):
        hero = docs / f'assets/img/hero-board-{theme}.svg'
        if not hero.is_file():
            errors.append(f'missing {hero.name}')
        else:
            svg = hero.read_text(encoding='utf-8')
            tm = re.search(r'<svg\b[^>]*\bdata-task="([^"]*)"', svg)
            task_id = tm.group(1) if tm else None
            if task_id != hero_id:
                errors.append(f'hero render task {task_id!r} != hero board id {hero_id!r}')
            if not re.search(r'<svg\b[^>]*\bviewBox="(-?[\d.]+) (-?[\d.]+) ([\d.]+) ([\d.]+)"', svg):
                errors.append('hero render missing numeric viewBox')
            for cls in ('layer-bc', 'layer-fc', 'layer-edge', 'layer-hole', 'tick', 'frame'):
                if f'class="{cls}"' not in svg:
                    errors.append(f'hero render missing {cls}')
            hole_count = len(re.findall(r'class="hole"', svg))
            if hole_count == 0:
                errors.append('hero render has no drill holes')
                hole_count = 0
            if '<script' in svg or re.search(r'(?:xlink:)?href="(?:https?:)?//', svg) or re.search(r'\son[a-z]+="', svg):
                errors.append('hero render must stay passive (no scripts, handlers or remote refs)')
            if not re.search(r'class="fc"', svg) or not re.search(r'class="bc"', svg):
                errors.append('hero render has no copper geometry')
            if re.search(r'<text[^>]*>[^<]*走线示意', svg):
                errors.append('hero render must not call itself an illustration')
    if '走线示意' in bg:
        errors.append('bg-pcb.js still says 走线示意')
    return {'tasks': len(tasks), 'tiers': counts, 'hero_task': task_id, 'hero_holes': hole_count, 'errors': errors}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('task', nargs='?', default=DEFAULT_TASK)
    ap.add_argument('--layers-dir', type=Path, help='Use already exported per-layer SVGs')
    ap.add_argument('--out', type=Path, default=OUT)
    ap.add_argument('--check', action='store_true', help='Validate catalog board IDs and static hero render')
    args = ap.parse_args()
    if args.check:
        report = check_site()
        print(json.dumps(report, ensure_ascii=False))
        raise SystemExit(1 if report['errors'] else 0)
    catalog = json.loads(CATALOG.read_text(encoding='utf-8'))
    task = next((t for t in catalog['tasks'] if t['id'] == args.task), None)
    if not task:
        raise SystemExit(f'Unknown task: {args.task}')
    if args.layers_dir:
        layers_dir = args.layers_dir
        tmp = None
    else:
        tmp = tempfile.TemporaryDirectory(prefix='hero-render-')
        work = Path(tmp.name)
        layers_dir = export_layers(task, work)
    svg = build_svg(layers_dir, task)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(svg, encoding='utf-8')
    print(json.dumps({'task': task['id'], 'out': str(args.out), 'bytes': len(svg.encode())}))


if __name__ == '__main__':
    main()

"""KiCad 9 DSN export worker. Runs in the pinned image with no host dependencies."""
from decimal import Decimal, ROUND_CEILING
import json
from pathlib import Path
import re
import sys

POLICY = "project-default-floors-v1"
KEYS = ("track_width", "via_diameter", "via_drill")
MINIMA = ("min_track_width", "min_via_diameter", "min_through_hole_diameter",
          "min_via_annular_width")


def _nm(value):
    if type(value) not in (int, float, Decimal):
        raise ValueError("Expected numeric KiCad dimensions")
    mm = Decimal(str(value))
    if not mm.is_finite() or mm < 0 or mm > 2147:
        raise ValueError("Invalid KiCad dimension")
    return int((mm * 1_000_000).to_integral_value(rounding=ROUND_CEILING))


def _exportable(nm):
    # The pinned DSN writer prints six significant figures in micrometres.
    # Round upward before export so e.g. 1410.123 um never becomes 1410.12.
    quantum = 10 ** max(0, len(str(nm)) - 6)
    return ((nm + quantum - 1) // quantum) * quantum


def align_default(defaults, floors):
    """All arguments and results are integer nanometres. Never shrink a setting."""
    width, via, drill = defaults
    min_width, min_via, min_drill, ring = floors
    drill = _exportable(max(drill, min_drill))
    via = _exportable(max(via, min_via, drill + 2 * ring))
    width = _exportable(max(width, min_width))
    if not (0 < width and 0 < drill < via <= 2147483647):
        raise ValueError("Invalid default track or via geometry")
    return width, via, drill


def _children(node, tag):
    return [x for x in node if isinstance(x, list) and x and x[0] == tag]


def _one(node, tag):
    result, = _children(node, tag)
    return result


def verify_export(text, expected_nm):
    """Check the serialized global and class rules, via binding and every pad layer."""
    # Specctra's special (string_quote ") declaration is not a quoted string.
    stack = [[]]
    tokens = re.finditer(r'\(|\)|"(?:[^"\\]|\\.)*"|[^\s()"]+|\S',
                         text.replace('(string_quote ")', '(string_quote quote)', 1))
    for match in tokens:
        token = match.group()
        if token == '(':
            stack.append([])
        elif token == ')':
            if len(stack) == 1:
                raise ValueError("Unexpected DSN closing parenthesis")
            item = stack.pop()
            stack[-1].append(item)
        else:
            stack[-1].append(token.strip('"'))
    if len(stack) != 1:
        raise ValueError("Incomplete DSN")
    root, = stack[0]
    if root[0] != "pcb" or _one(root, "unit") != ["unit", "um"]:
        raise ValueError("Expected a KiCad DSN in micrometres")
    structure = _one(root, "structure")
    default, = [c for c in _children(_one(root, "network"), "class") if c[1] == "kicad_default"]
    width, diameter, drill = expected_nm

    def check(value, nm):
        if not re.fullmatch(r"\d+(?:\.\d+)?(?:[eE][+-]?\d+)?", value) or Decimal(value) * 1000 != nm:
            raise ValueError(f"Unexpected DSN dimension {value} um, expected {nm} nm")

    for section in (structure, default):
        _, actual = _one(_one(section, "rule"), "width")
        check(actual, width)
    _, via = _one(_one(default, "circuit"), "use_via")
    layers = {layer[1] for layer in _children(structure, "layer")}
    match = re.fullmatch(r"Via\[0-(\d+)\]_([^:]+):([^_]+)_um", via)
    if (not match or len(layers) < 2 or int(match[1]) != len(layers) - 1
            or via not in _one(structure, "via")[1:]):
        raise ValueError("Invalid default through-via binding")
    check(match[2], diameter)
    check(match[3], drill)
    pad, = [p for p in _children(_one(root, "library"), "padstack") if p[1] == via]
    circles = [_one(shape, "circle") for shape in _children(pad, "shape")]
    if len(circles) != len(layers) or {c[1] for c in circles} != layers:
        raise ValueError("Incomplete via padstack")
    for circle in circles:
        check(circle[2], diameter)


def export(source, target):
    import pcbnew

    project = source.with_suffix(".kicad_pro")
    data = json.loads(project.read_text(encoding="utf-8"), parse_float=Decimal) if project.exists() else {}
    rules = data.get("board", {}).get("design_settings", {}).get("rules", {})
    declared = [_nm(rules.get(k, 0)) for k in MINIMA]
    board = pcbnew.LoadBoard(str(source))
    settings = board.GetDesignSettings()
    native = (settings.m_TrackMinWidth, settings.m_ViasMinSize,
              settings.m_MinThroughDrill, settings.m_ViasMinAnnularWidth)
    floors = tuple(max(x, y) for x, y in zip(declared, native))
    nc = settings.m_NetSettings.GetDefaultNetclass()
    before = (nc.GetTrackWidth(), nc.GetViaDiameter(), nc.GetViaDrill())
    after = align_default(before, floors)
    # This postcondition stays active even when Python assertions are disabled.
    if (any(value < max(old, floor) for value, old, floor in zip(after, before, floors[:3]))
            or after[1] - after[2] < 2 * floors[3]):
        raise ValueError("Default netclass fell below a project or existing minimum")
    nc.SetTrackWidth(after[0])
    nc.SetViaDiameter(after[1])
    nc.SetViaDrill(after[2])
    if not pcbnew.ExportSpecctraDSN(board, str(target)):
        raise ValueError("KiCad failed to export DSN")
    verify_export(target.read_text(encoding="utf-8"), after)
    return {"policy": POLICY, "floors_nm": dict(zip(MINIMA, floors)),
            "before_nm": dict(zip(KEYS, before)), "exported_nm": dict(zip(KEYS, after))}


if __name__ == "__main__":
    audit = export(Path(sys.argv[1]), Path(sys.argv[2]))
    Path("/work/audit.json").write_text(json.dumps(audit))

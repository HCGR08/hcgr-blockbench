"""Compare cube edges in static Blockbench model space, before display transforms."""

import math


# Keep the accepted schema explicit: an unfamiliar transform must not become identity.
_PROJECT = set("""
    meta name model_identifier visible_box variable_placeholders variable_placeholder_buttons
    timeline_setups unhandled_root_fields resolution elements groups outliner textures
    texture_groups animations animation_controllers display overrides credit ambientocclusion
    front_gui_light gui_light backgrounds export_options modded_entity_version
    parent java_block_version multi_file_ruleset ai_used ai_agents
""".split())
_META = {"format_version", "model_format", "box_uv", "per_texture_uv_size"}
_NODE = set("""
    uuid type name origin rotation color export visibility locked autouv shade mirror_uv
    render_order allow_mirror_modeling scope selected primary_selected _static
""".split())
_CUBE = _NODE | set("from to faces box_uv uv_offset light_emission inflate rescale stretch".split())
_GROUP = _NODE | {"isOpen", "reset", "bedrock_binding", "children"}
_REF = {"uuid", "children", "isOpen"}


def _fields(obj, allowed, where):
    if not isinstance(obj, dict):
        raise ValueError(f"{where}: expected an object")
    for field in obj:
        if field not in allowed:
            raise ValueError(f"{where}: unsupported field {field!r}")


def _array(value, where):
    if not isinstance(value, list):
        raise ValueError(f"{where}: expected a list")
    return value


def _identifier(value, where):
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{where}: expected a nonempty identifier")
    return value


def _number(value, where):
    if type(value) in (int, float):
        try:
            if math.isfinite(value):
                return float(value)
        except OverflowError:
            pass
    raise ValueError(f"{where}: expected a finite number")


def _vector(value, where):
    if not isinstance(value, list) or len(value) != 3:
        raise ValueError(f"{where}: expected three coordinates")
    return tuple(_number(x, where) for x in value)


def _turns(node, uid):
    angles = _vector(node.get("rotation", [0, 0, 0]), f"{uid}.rotation")
    if any(angles) and "origin" not in node:
        raise ValueError(f"{uid}: rotation requires an explicit origin")
    origin = _vector(node.get("origin", [0, 0, 0]), f"{uid}.origin")
    turns = []
    # ZYX Euler: act on points around X, then Y, then Z. Keep quarter turns exact.
    for axis, angle in enumerate(angles):
        angle = math.remainder(angle, 360)
        if not angle:
            continue
        if angle % 90 == 0:
            c, s = ((1, 0), (0, 1), (-1, 0), (0, -1))[int(angle / 90)]
        else:
            r = math.radians(angle)
            c, s = math.cos(r), math.sin(r)
        i, j = (axis + 1) % 3, (axis + 2) % 3
        turns.append((i, j, origin[i], origin[j], c, s))
    return turns


def _geometry(model):
    _fields(model, _PROJECT, "model")
    meta = model.get("meta", {})
    _fields(meta, _META, "meta")
    if meta.get("model_format", "free") not in ("free", "java_block"):
        raise ValueError("only standard free and java_block rotation conventions are supported")
    if model.get("animations", []) != [] or model.get("animation_controllers", []) != []:
        raise ValueError("only static models are supported")
    version = str(meta.get("format_version", "")).split(".")[0]
    if version not in ("", "3", "4", "5"):
        raise ValueError("unsupported format_version")
    separate = "groups" in model or version == "5"
    bounds, turns, parents = {}, {}, {}
    for cube in _array(model.get("elements"), "elements"):
        _fields(cube, _CUBE, "element")
        uid = _identifier(cube.get("uuid"), "element.uuid")
        if uid in bounds:
            raise ValueError(f"duplicate uuid: {uid}")
        if (cube.get("type", "cube") != "cube" or cube.get("rescale", False) is not False
                or _number(cube.get("inflate", 0), f"{uid}.inflate") != 0
                or _vector(cube.get("stretch", [1, 1, 1]), f"{uid}.stretch") != (1, 1, 1)):
            raise ValueError(f"{uid}: expected a cube without rescale, inflate or stretch")
        lo = _vector(cube.get("from"), f"{uid}.from")
        hi = _vector(cube.get("to"), f"{uid}.to")
        if any(a >= b for a, b in zip(lo, hi)):
            raise ValueError(f"{uid}: cube dimensions must be positive")
        bounds[uid] = (lo, hi)
        turns[uid] = _turns(cube, uid)

    groups = {}
    for group in _array(model.get("groups", []), "groups"):
        _fields(group, _GROUP, "group")
        uid = _identifier(group.get("uuid"), "group.uuid")
        if uid in groups or uid in bounds:
            raise ValueError(f"duplicate uuid: {uid}")
        if group.get("children", []) != []:
            raise ValueError(f"{uid}: separate group children must be empty; use outliner")
        groups[uid] = group

    # Every node must have exactly one placement, including empty groups.
    roots = _array(model.get("outliner", list(bounds)), "outliner")
    pending = [(root, None) for root in roots]
    while pending:
        node, parent = pending.pop()
        if isinstance(node, str):
            uid = node
            if uid not in bounds:
                raise ValueError(f"unknown cube in outliner: {uid}")
        else:
            _fields(node, _REF if separate else _GROUP, "outliner group")
            uid = _identifier(node.get("uuid"), "outliner group.uuid")
            if uid in bounds:
                raise ValueError(f"duplicate uuid: {uid}")
            group = groups.get(uid) if separate else node
            if group is None or (not separate and not version and node.keys() <= _REF):
                raise ValueError(f"missing group definition: {uid}")
            if (group.get("type", "group") != "group" or group.get("reset", False) is not False
                    or group.get("bedrock_binding", "") != ""):
                raise ValueError(f"{uid}: unsupported group transform")
            turns[uid] = _turns(group, uid)
            children = _array(node.get("children"), f"{uid}.children")
            pending.extend((child, uid) for child in children)
        if uid in parents:
            raise ValueError(f"duplicate outliner placement: {uid}")
        parents[uid] = parent
    missing = (bounds.keys() | groups.keys()) - parents.keys()
    if missing:
        raise ValueError(f"missing outliner placement: {min(missing)}")
    return bounds, turns, parents


def _edge(spec, where, bounds, turns, parents):
    if not isinstance(spec, list) or len(spec) != 3:
        raise ValueError(f"{where}: expected [uuid, corner, corner]")
    uid, start, end = spec
    if _identifier(uid, where) not in bounds:
        raise ValueError(f"{where}: unknown cube {uid}")
    for code in (start, end):
        if not isinstance(code, str) or len(code) != 3 or set(code) - {"0", "1"}:
            raise ValueError(f"{where}: expected three binary digits")
    if sum(x != y for x, y in zip(start, end)) != 1:
        raise ValueError(f"{where}: corners must differ on exactly one axis")
    points = [[bounds[uid][int(bit)][i] for i, bit in enumerate(code)] for code in (start, end)]
    # Bind-pose origins share model coordinates. Apply the innermost pivot first.
    while uid is not None:
        for i, j, x, y, c, s in turns[uid]:
            for p in points:
                u, v = p[i] - x, p[j] - y
                p[i], p[j] = x + (c * u - s * v), y + (s * u + c * v)
        uid = parents[uid]
    if not all(math.isfinite(x) for p in points for x in p):
        raise ValueError(f"{where}: non-finite endpoint")
    return points


def check_joints(model: dict, pairs: list[dict], tolerance: float) -> list[dict]:
    """Return endpoints in input order; score the better of the two matchings."""
    tolerance = _number(tolerance, "tolerance")
    if tolerance < 0 or not _array(pairs, "pairs"):
        raise ValueError("expected nonnegative tolerance and at least one pair")
    geometry = _geometry(model)
    results, names = [], set()
    for pair in pairs:
        _fields(pair, {"name", "a", "b"}, "pair")
        name = _identifier(pair.get("name"), "pair.name")
        if name in names:
            raise ValueError(f"duplicate pair name: {name}")
        names.add(name)
        a = _edge(pair.get("a"), f"{name}.a", *geometry)
        b = _edge(pair.get("b"), f"{name}.b", *geometry)
        if pair["a"][0] == pair["b"][0]:
            raise ValueError(f"{name}: expected two different cubes")
        direct = max(math.dist(a[0], b[0]), math.dist(a[1], b[1]))
        reverse = max(math.dist(a[0], b[1]), math.dist(a[1], b[0]))
        error = min(direct, reverse)
        if not math.isfinite(error):
            raise ValueError(f"{name}: non-finite distance")
        results.append({"name": name, "a": a, "b": b, "error": error, "ok": error <= tolerance})
    return results

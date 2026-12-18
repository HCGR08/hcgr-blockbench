"""Read-only, opt-in checks on plain JSON Blockbench projects."""

import argparse
import json
import math
from pathlib import Path
import struct
import sys
import zlib

if __package__:
    from .joints import check_joints
    from .uv import check_uv
else:
    from joints import check_joints
    from uv import check_uv


def read_json(path):
    with path.open(encoding="utf-8-sig") as stream:
        return json.load(stream)


def inventory(model, limit=None):
    if not isinstance(model, dict) or not isinstance(model.get("meta"), dict):
        raise ValueError("Expected a plain JSON .bbmodel with meta")
    elements = model.get("elements")
    if not isinstance(elements, list):
        raise ValueError("Expected an elements array")
    cubes = meshes = hidden = 0
    seen = set()
    for i, obj in enumerate(elements):
        uid = obj.get("uuid") if isinstance(obj, dict) else None
        if not isinstance(uid, str) or not uid.strip() or uid in seen:
            raise ValueError(f"elements[{i}]: missing or duplicate uuid")
        seen.add(uid)
        kind = obj.get("type", "cube")
        if kind == "cube":
            for field in ("from", "to"):
                p = obj.get(field)
                if not isinstance(p, list) or len(p) != 3 or not all(
                    type(x) in (int, float) and math.isfinite(x) for x in p
                ):
                    raise ValueError(f"elements[{i}].{field}: invalid coordinates")
            cubes += 1
            hidden += obj.get("visibility") is False
        elif kind == "mesh":
            meshes += 1
    return {
        "ok": 0 < cubes == len(elements) and (limit is None or cubes <= limit),
        "format": model["meta"].get("model_format"),
        "cubes": cubes, "directly_hidden_cubes": hidden, "meshes": meshes,
        "other_elements": len(elements) - cubes - meshes, "max_cubes": limit,
    }


# Compare serialized structure, not the current thumbnail, selection or UV arrangement.
_LOCKED = {
    "type", "uuid", "name", "from", "to", "origin", "rotation", "rotation_axis",
    "inflate", "stretch", "rescale", "scale", "position", "visibility", "export",
    "reset", "bedrock_binding", "parent", "pivot", "transform", "offset",
}


def _nodes(items):
    if not isinstance(items, list):
        raise ValueError("Expected an array of model nodes")
    result = []
    for node in items:
        if isinstance(node, str):
            result.append(node)
        elif isinstance(node, dict):
            entry = {k: v for k, v in node.items() if k in _LOCKED}
            if "children" in node:
                entry["children"] = _nodes(node["children"])
            result.append(entry)
        else:
            raise ValueError("Invalid model node")
    return result


def _layout(model):
    result = {key: model.get(key) for key in (
        "parent", "display", "animations", "animation_controllers", "java_block_version",
    )}
    result["format"] = model["meta"].get("model_format")
    for key in ("elements", "groups", "outliner"):
        result[key] = _nodes(model.get(key, []))
    return result


def compare_layout(before, after):
    inventory(before)
    a, b = _layout(before), _layout(after)
    changed = [key for key in a if a[key] != b[key]]
    return {"ok": not changed, "changed_sections": changed}


def png_size(path):
    """Read only the PNG signature and checksummed IHDR, never image pixels."""
    with path.open("rb") as stream:
        head = stream.read(33)
    if len(head) != 33 or head[:16] != b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR":
        raise ValueError("Expected PNG with an IHDR header")
    if zlib.crc32(head[12:29]) != int.from_bytes(head[29:], "big"):
        raise ValueError("Invalid PNG IHDR checksum")
    width, height = struct.unpack(">II", head[16:24])
    if not (0 < width < 2**31 and 0 < height < 2**31):
        raise ValueError("Invalid PNG dimensions")
    return [width, height]


def check_atlas(model, png, expected):
    textures = model.get("textures")
    res = model.get("resolution")
    if not isinstance(textures, list) or len(textures) != 1 or not isinstance(textures[0], dict):
        raise ValueError("--atlas needs exactly one static texture")
    if not isinstance(res, dict):
        raise ValueError("Missing resolution")
    texture = textures[0]
    axes = ("width", "height")
    sizes = {
        "project_uv": [res.get(k) for k in axes],
        "texture_uv": [texture.get("uv_" + k, res.get(k)) for k in axes],
        "png_ihdr": png_size(png),
    }
    if any(k in texture for k in axes):
        sizes["declared_pixels"] = [texture.get(k) for k in axes]
    matches = all(size == expected and all(type(v) in (int, float) for v in size)
                  for size in sizes.values())
    return {"ok": matches, "expected": expected, **sizes}


def main():
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("project", type=Path)
    parser.add_argument("--max-cubes", type=int, help="include hidden and non-exported cubes")
    parser.add_argument("--baseline", type=Path, help="lock structure for a repaint")
    parser.add_argument("--unique-uv", action="store_true", help="require independent face UVs")
    parser.add_argument("--png", type=Path, help="explicit path, never read from model")
    parser.add_argument("--atlas", metavar="WxH", help="one static atlas, e.g. 128x128")
    parser.add_argument("--joints", type=Path, help="JSON array of named edge pairs")
    parser.add_argument("--tolerance", type=float, help="edge tolerance, model units (default 1e-6)")
    args = parser.parse_args()
    if args.max_cubes is not None and args.max_cubes < 0:
        parser.error("--max-cubes cannot be negative")
    if (args.png is None) != (args.atlas is None):
        parser.error("use --png and --atlas together")
    if args.tolerance is not None and not args.joints:
        parser.error("--tolerance requires --joints")
    try:
        model = read_json(args.project)
        checks = {"inventory": inventory(model, args.max_cubes)}
        if args.baseline:
            checks["layout"] = compare_layout(read_json(args.baseline), model)
        if args.unique_uv:
            checks["uv"] = check_uv(model)
        if args.png:
            target = [int(n) for n in args.atlas.lower().split("x")]
            if len(target) != 2 or min(target) < 1:
                raise ValueError("--atlas must be a positive WxH pair")
            checks["atlas"] = check_atlas(model, args.png, target)
        if args.joints:
            tol = 1e-6 if args.tolerance is None else args.tolerance
            pairs = check_joints(model, read_json(args.joints), tol)
            checks["joints"] = {"ok": all(p["ok"] for p in pairs), "tolerance": tol,
                                "max_error": max(p["error"] for p in pairs), "pairs": pairs}
        ok = all(item["ok"] for item in checks.values())
        print(json.dumps({"ok": ok, "checks": checks, "scope": "requested static checks only"},
                         indent=2, allow_nan=False))
        return 0 if ok else 1
    except (OSError, ValueError, OverflowError, RecursionError) as error:
        print(f"review: {error}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())

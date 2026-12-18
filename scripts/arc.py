"""Build a static, untextured Blockbench guard from rectangular chords.

The circle is centered at the origin, with the arc symmetric about -Y.
Only the outer edges coincide. The square ends overlap on the inside of
each bend: ordinary cubes cannot provide mitered ends.
"""

import argparse
import json
import math
from pathlib import Path
from uuid import NAMESPACE_URL, uuid5


FACES = ("north", "east", "south", "west", "up", "down")
MIN_SIZE = 0.001
MAX_SIZE = 256


def build_guard(radius: float, sweep: float, parts: int, thickness: float, width: float):
    if not 2 <= parts <= 256:
        raise ValueError("parts must be between 2 and 256")
    if not 0 < sweep < 360:
        raise ValueError("sweep must be strictly between 0 and 360 degrees")
    for key, value in (("radius", radius), ("width", width), ("thickness", thickness)):
        if not MIN_SIZE <= value <= MAX_SIZE:
            raise ValueError(f"{key} must be between {MIN_SIZE} and {MAX_SIZE}")

    step = sweep / parts
    half_angle = math.radians(step / 2)
    half_chord = radius * math.sin(half_angle)
    apothem = radius * math.cos(half_angle)
    if 2 * half_chord < MIN_SIZE:
        raise ValueError(f"chord length must be at least {MIN_SIZE}")
    if thickness >= apothem:
        raise ValueError("thickness must be less than the distance from chord to center")

    namespace = uuid5(
        NAMESPACE_URL, f"urn:hcgr:arc:{radius}:{sweep}:{parts}:{thickness}:{width}"
    )
    elements = []
    joints = []
    for i in range(parts):
        uid = str(uuid5(namespace, str(i)))
        # Rotate the chord at y = -apothem about the circle center. Its two
        # endpoints land at (R sin t, -R cos t) for t = angle +/- step/2.
        angle = (i - (parts - 1) / 2) * step
        elements.append({
            "type": "cube",
            "name": f"guard_{i + 1}",
            "uuid": uid,
            "origin": [0, 0, 0],
            "rotation": [0, 0, angle],
            "from": [-half_chord, -apothem, -width / 2],
            "to": [half_chord, -apothem + thickness, width / 2],
            "box_uv": False,
            "faces": {face: {"uv": [0, 0, 1, 1], "texture": False} for face in FACES},
        })
        if i:
            # xyz bits select from (0) or to (1); both edges run from -Z to +Z.
            joints.append({
                "name": f"j{i}",
                "a": [elements[i - 1]["uuid"], "100", "101"],
                "b": [uid, "000", "001"],
            })

    model = {
        "meta": {"format_version": "4.10", "model_format": "free", "box_uv": False},
        "name": "guard",
        "resolution": {"width": 16, "height": 16},
        "elements": elements,
        "outliner": [cube["uuid"] for cube in elements],
        "textures": [],
        "animations": [],
    }
    return model, joints


def main():
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False,
                                     formatter_class=argparse.ArgumentDefaultsHelpFormatter)
    parser.add_argument("output", type=Path, help="new directory under an existing parent")
    parser.add_argument("--radius", type=float, default=12.0, help="outer endpoint radius")
    parser.add_argument("--sweep", type=float, default=90.0, help="open arc angle in degrees")
    parser.add_argument("--parts", type=int, default=4, help="number of cubes (2 to 256)")
    parser.add_argument("--thickness", type=float, default=1.0, help="inward chord offset")
    parser.add_argument("--width", type=float, default=3.0, help="total span along Z")
    args = parser.parse_args()

    try:
        model, joints = build_guard(args.radius, args.sweep, args.parts, args.thickness, args.width)
        args.output.mkdir()
        for name, data in (("guard.bbmodel", model), ("joints.json", joints)):
            with (args.output / name).open("x", encoding="utf-8", newline="\n") as stream:
                json.dump(data, stream, allow_nan=False, indent=2)
                stream.write("\n")
        print(f"Created guard.bbmodel and joints.json: {args.parts} cubes, "
              f"{len(joints)} outer joints. No texture; UVs are placeholders.")
    except (ValueError, OSError) as error:
        parser.error(str(error))


if __name__ == "__main__":
    main()

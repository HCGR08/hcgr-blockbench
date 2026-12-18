import json
import math
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from uuid import UUID


SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "arc.py"


def world_corner(cube, bits):
    x, y, z = (cube["to" if bit == "1" else "from"][i] for i, bit in enumerate(bits))
    ox, oy, _ = cube["origin"]
    angle = math.radians(cube["rotation"][2])
    c, s = math.cos(angle), math.sin(angle)
    return (ox + c * (x - ox) - s * (y - oy), oy + s * (x - ox) + c * (y - oy), z)


class ArcTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)

    def run_cli(self, output, *args, success=True):
        result = subprocess.run(
            [sys.executable, "-B", "-X", "utf8", SCRIPT, output, *args],
            capture_output=True, encoding="utf-8", timeout=10,
        )
        self.assertEqual(result.returncode, 0 if success else 2, result.stderr)

    def test_default_model_and_reproducibility(self):
        first, second = self.root / "first", self.root / "second"
        self.run_cli(first)
        self.run_cli(second, "--radius", "12", "--sweep", "90", "--parts", "4",
                     "--thickness", "1", "--width", "3")
        self.assertEqual({p.name for p in first.iterdir()}, {"guard.bbmodel", "joints.json"})
        for path in first.iterdir():
            self.assertEqual(path.read_bytes(), (second / path.name).read_bytes())

        model = json.loads((first / "guard.bbmodel").read_bytes())
        self.assertEqual(model["meta"]["model_format"], "free")
        self.assertEqual(model["meta"]["format_version"], "4.10")
        self.assertEqual(model["textures"], [])
        self.assertEqual(model["animations"], [])
        ids = [cube["uuid"] for cube in model["elements"]]
        self.assertEqual(model["outliner"], ids)
        self.assertEqual(len(ids), 4)
        self.assertEqual(len({UUID(uid) for uid in ids}), 4)
        self.assertEqual(len(json.loads((first / "joints.json").read_bytes())), 3)
        for cube in model["elements"]:
            self.assertEqual(cube["type"], "cube")
            self.assertEqual(set(cube["faces"]), {"north", "south", "east", "west", "up", "down"})
            for face in cube["faces"].values():
                self.assertIs(face["texture"], False)

    def test_outer_edges_and_inward_thickness(self):
        output = self.root / "wide arc"
        self.run_cli(output, "--radius", "9.5", "--sweep", "224", "--parts", "7",
                     "--thickness", "0.6", "--width", "2.5")
        cubes = json.loads((output / "guard.bbmodel").read_bytes())["elements"]
        joints = json.loads((output / "joints.json").read_bytes())
        self.assertEqual(len(cubes), 7)
        self.assertEqual(len(joints), 6)
        for i, cube in enumerate(cubes):
            self.assertEqual(cube["rotation"][:2], [0, 0])
            for side in (0, 1):
                angle = math.radians(-90 - 112 + (i + side) * 32)
                for end, z in enumerate((-1.25, 1.25)):
                    outer = world_corner(cube, f"{side}0{end}")
                    inner = world_corner(cube, f"{side}1{end}")
                    expected = (9.5 * math.cos(angle), 9.5 * math.sin(angle), z)
                    self.assertLess(math.dist(outer, expected), 1e-10)
                    self.assertAlmostEqual(math.dist(outer, inner), 0.6)
                    self.assertLess(math.hypot(*inner[:2]), 9.5)

        for i, joint in enumerate(joints, 1):
            prev, curr = cubes[i - 1], cubes[i]
            self.assertEqual(joint["name"], f"j{i}")
            self.assertEqual(joint["a"], [prev["uuid"], "100", "101"])
            self.assertEqual(joint["b"], [curr["uuid"], "000", "001"])
            for a, b in zip(joint["a"][1:], joint["b"][1:]):
                self.assertLess(math.dist(world_corner(prev, a), world_corner(curr, b)), 1e-10)

    def test_invalid_parameters_leave_no_output(self):
        output = self.root / "invalid"
        for args in (
            ("--radius", "-1"), ("--width", "nan"), ("--width", "257"),
            ("--sweep", "inf"), ("--sweep", "0"), ("--sweep", "360"),
            ("--sweep", "1e-12"), ("--parts", "1"), ("--parts", "257"),
            ("--parts", "2.5"), ("--thickness", "0"),
            ("--radius", "1", "--thickness", "0.99"),
        ):
            with self.subTest(args=args):
                self.run_cli(output, *args, success=False)
                self.assertFalse(output.exists())

    def test_existing_directories_are_untouched(self):
        self.run_cli(self.root, success=False)
        self.assertEqual(list(self.root.iterdir()), [])
        output = self.root / "existing"
        self.run_cli(output)
        before = {p.name: p.read_bytes() for p in output.iterdir()}
        self.run_cli(output, "--parts", "5", success=False)
        self.assertEqual({p.name: p.read_bytes() for p in output.iterdir()}, before)


if __name__ == "__main__":
    unittest.main()

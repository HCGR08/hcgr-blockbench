import json
from copy import deepcopy
from pathlib import Path
import struct
import subprocess
import sys
import tempfile
import unittest
import zlib

from scripts.review import check_atlas, compare_layout, inventory, png_size


ROOT = Path(__file__).resolve().parents[1]
GUARD = ROOT / "examples" / "guard.bbmodel"
JOINTS = ROOT / "examples" / "joints.json"


class ReviewTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.work = Path(temp.name)
        self.model = json.loads(GUARD.read_bytes())

    def run_cli(self, *args, status=0):
        proc = subprocess.run([sys.executable, "-B", "-X", "utf8", ROOT / "scripts" / "review.py",
                               *args], cwd=self.work, capture_output=True, encoding="utf-8", timeout=15)
        self.assertEqual(proc.returncode, status, proc.stderr or proc.stdout)
        self.assertNotIn("Traceback", proc.stderr)
        if status != 2:
            report = json.loads(proc.stdout)
            self.assertEqual(report["ok"], not status)
            return report["checks"]

    def test_real_example_and_a_gap(self):
        report = self.run_cli(GUARD, "--max-cubes", "4", "--joints", JOINTS)
        self.assertEqual(set(report), {"inventory", "joints"})
        self.assertLess(report["joints"]["max_error"], 1e-10)
        self.assertEqual(len(report["joints"]["pairs"]), 3)
        self.model["elements"][1]["to"][2] += 0.125
        path = self.work / "gap.bbmodel"
        path.write_text(json.dumps(self.model), encoding="utf-8-sig")
        original = path.read_bytes()
        bad = self.run_cli(path, "--joints", JOINTS, "--baseline", GUARD, status=1)
        self.assertAlmostEqual(bad["joints"]["max_error"], 0.125)
        self.assertEqual(bad["layout"]["changed_sections"], ["elements"])
        self.assertEqual(original, path.read_bytes())

    def test_hidden_elements_still_cost_and_non_cubes_fail(self):
        self.model["elements"][0].update(visibility=False, export=False)
        report = inventory(self.model, 3)
        self.assertFalse(report["ok"])
        self.assertEqual((report["cubes"], report["directly_hidden_cubes"]), (4, 1))
        self.model["elements"].append({"type": "mesh", "uuid": "hidden", "visibility": False})
        self.assertEqual(inventory(self.model)["meshes"], 1)
        self.assertFalse(inventory(self.model)["ok"])
        self.model["elements"][0]["uuid"] = "hidden"
        with self.assertRaises(ValueError):
            inventory(self.model)

    def test_uv_change_vs_group_and_display_change(self):
        self.model["outliner"] = [{"uuid": "parent", "children": self.model["outliner"]}]
        after = deepcopy(self.model)
        after["elements"][0]["faces"]["up"]["uv"] = [2, 0, 3, 1]
        after["outliner"][0]["isOpen"] = True
        self.assertTrue(compare_layout(self.model, after)["ok"])
        after["outliner"][0]["children"].reverse()
        after["display"] = {"gui": {"scale": [1, 0.9, 1]}}
        self.assertEqual(set(compare_layout(self.model, after)["changed_sections"]),
                         {"outliner", "display"})

    def test_png_dimensions_and_corrupt_header(self):
        # Only an IHDR fixture, not image data.
        ihdr = b"IHDR" + struct.pack(">IIBBBBB", 128, 64, 8, 6, 0, 0, 0)
        data = b"\x89PNG\r\n\x1a\n\x00\x00\x00\r" + ihdr + struct.pack(">I", zlib.crc32(ihdr))
        path = self.work / "header.bin"
        path.write_bytes(data)
        self.assertEqual(png_size(path), [128, 64])
        texture = {"uv_width": 128, "uv_height": 64, "width": 128, "height": 64}
        self.model.update(textures=[texture], resolution={"width": 128, "height": 64})
        self.assertTrue(check_atlas(self.model, path, [128, 64])["ok"])
        for key in ("width", "uv_width"):
            texture[key] = 64
            self.assertFalse(check_atlas(self.model, path, [128, 64])["ok"])
            texture[key] = 128
        self.model["resolution"]["height"] = 128
        self.assertFalse(check_atlas(self.model, path, [128, 64])["ok"])
        for bad in (b"", data[:-1], data[:19] + b"\x01" + data[20:]):
            path.write_bytes(bad)
            with self.assertRaises(ValueError):
                png_size(path)

    def test_budget_uv_and_bad_input_fail_separately(self):
        self.assertFalse(self.run_cli(GUARD, "--max-cubes", "3", status=1)["inventory"]["ok"])
        self.assertFalse(self.run_cli(GUARD, "--unique-uv", status=1)["uv"]["ok"])
        for args in ((JOINTS,), (GUARD, "--png", GUARD), (GUARD, "--tolerance", "0"),
                     (GUARD, "--joints", JOINTS, "--tolerance", "nan"),
                     (GUARD, "--png", GUARD, "--atlas", "128"), (GUARD, "--max-cubes", "-2")):
            self.run_cli(*args, status=2)

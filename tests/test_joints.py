import math
import unittest
from copy import deepcopy

from scripts.joints import check_joints


def flat():
    return {"elements": [
        {"type": "cube", "uuid": "a", "from": [0, 0, 0], "to": [1, 2, 1]},
        {"uuid": "b", "from": [1, 0, 0], "to": [2, 2, 1]},
    ]}


def nested(separate):
    a = {"uuid": "a", "from": [1, 1, 0], "to": [2, 3, 1],
         "rotation": [0, 0, 90], "origin": [1, 1, 0]}
    b = {"uuid": "b", "from": [0, -1, 2], "to": [1, 1, 3]}
    inner = {"uuid": "inner", "origin": [1, 0, 1], "rotation": [0, 90, 0]}
    outer = {"uuid": "outer", "origin": [0, 1, 1], "rotation": [90, 0, 0]}
    model = {"elements": [a, b], "meta": {"format_version": "5.0" if separate else "4.10"}}
    if separate:
        model["groups"] = [inner, outer]
        inner = {"uuid": "inner", "isOpen": True}
        outer = {"uuid": "outer", "isOpen": False}
    model["outliner"] = [dict(outer, children=[dict(inner, children=["a"])]), "b"]
    return model


class JointTests(unittest.TestCase):
    def setUp(self):
        self.pair = {"name": "hinge", "a": ["a", "100", "110"], "b": ["b", "000", "010"]}

    def test_corner_selection_order_and_read_only(self):
        model = flat()
        pairs = [self.pair, {"name": "depth", "a": ["a", "100", "101"], "b": ["b", "001", "000"]}]
        before = deepcopy((model, pairs))
        rows = check_joints(model, pairs, 0)
        self.assertEqual([r["name"] for r in rows], ["hinge", "depth"])
        self.assertEqual(rows[0]["a"], [[1, 0, 0], [1, 2, 0]])
        self.assertEqual(rows[1]["b"], [[1, 0, 1], [1, 0, 0]])
        for row in rows:
            self.assertIs(row["ok"], True)
            self.assertEqual(row["error"], 0)
        rows[0]["b"][0][0] = 9
        self.assertEqual((model, pairs), before)

    def test_worse_endpoint_euclidean_distance_and_inclusive_limit(self):
        model = flat()
        model["elements"][1].update({"from": [1, 0, 3], "to": [2, 6, 4]})
        for edge in (["b", "000", "010"], ["b", "010", "000"]):
            pair = dict(self.pair, b=edge)
            row, = check_joints(model, [pair], 5)
            self.assertEqual(row["error"], 5)  # distances 3 and sqrt(4**2 + 3**2)
            self.assertIs(row["ok"], True)
            self.assertIs(check_joints(model, [pair], 4.99)[0]["ok"], False)

    def test_cube_then_two_nonconcentric_pivots(self):
        for separate in (False, True):
            with self.subTest(separate=separate):
                model = nested(separate)
                before = deepcopy(model)
                row, = check_joints(model, [self.pair], 0)
                # After the cube: (1,2,0), (-1,2,0); after inner: (0,2,1), (0,2,3).
                self.assertEqual(row["a"], [[0, 1, 2], [0, -1, 2]])
                self.assertEqual(row["b"], [[0, -1, 2], [0, 1, 2]])
                self.assertEqual(row["error"], 0)
                self.assertIs(row["ok"], True)
                self.assertEqual(model, before)

    def test_noncommuting_axes_in_one_rotation(self):
        model = flat()
        model["elements"][0].update(origin=[0, 0, 0], rotation=[90, 90, -90])
        row, = check_joints(model, [self.pair], 0)
        self.assertEqual(row["a"], [[0, 0, -1], [0, -2, -1]])

    def test_non_right_angle(self):
        model = flat()
        model["elements"][0].update(origin=[0, 0, 0], rotation=[0, 0, -30])
        row, = check_joints(model, [self.pair], 0)
        self.assertAlmostEqual(row["a"][0][0], math.sqrt(3) / 2)
        self.assertAlmostEqual(row["a"][1][1], math.sqrt(3) - 0.5)
        self.assertAlmostEqual(row["error"], math.sqrt(5 * (2 - math.sqrt(3))))

    def test_java_block_5_project_fields_and_empty_definition_children(self):
        model = nested(True)
        model["meta"].update(model_format="java_block", box_uv=False)
        model.update(parent="item/generated", java_block_version="1.21.6",
                     multi_file_ruleset="", ai_used=False, ai_agents=[])
        for node in model["elements"] + model["groups"]:
            node.update(scope=0, selected=False, primary_selected=False, _static=True)
        for group in model["groups"]:
            group["children"] = []
        row, = check_joints(model, [self.pair], 0)
        self.assertEqual(row["a"], [[0, 1, 2], [0, -1, 2]])
        self.assertIs(row["ok"], True)
        model["groups"][0]["children"] = ["b"]
        with self.assertRaises(ValueError):
            check_joints(model, [self.pair], 0)

    def test_same_cube_even_for_different_edges(self):
        for edge in (["a", "110", "100"], ["a", "000", "010"]):
            with self.subTest(edge=edge), self.assertRaises(ValueError):
                check_joints(flat(), [dict(self.pair, b=edge)], 1)

    def test_invalid_requests(self):
        for pairs in (None, [], {}, [None], [{}], [self.pair, self.pair],
                      [dict(self.pair, name=" ")], [dict(self.pair, name=42)]):
            with self.subTest(pairs=pairs), self.assertRaises(ValueError):
                check_joints(flat(), pairs, 0)
        for limit in (-1, True, None, "0", math.nan, math.inf, 10**400):
            with self.subTest(limit=limit), self.assertRaises(ValueError):
                check_joints(flat(), [self.pair], limit)

    def test_invalid_edges(self):
        for edge in (None, "abc", ["a", "000"], ["missing", "000", "010"],
                     ["a", 0, "010"], ["a", "00", "010"], ["a", "000", "020"],
                     ["a", "100", "100"], ["a", "000", "110"], ["a", "000", "111"]):
            with self.subTest(edge=edge), self.assertRaises(ValueError):
                check_joints(flat(), [dict(self.pair, a=edge)], 0)

    def test_invalid_cube_or_unsupported_transform(self):
        for change in (
            {"uuid": "b"}, {"uuid": ""}, {"type": "mesh"}, {"from": [False, 0, 0]},
            {"to": [1, 0, 1]}, {"to": [-1, 1, 1]}, {"to": [1, math.inf, 1]},
            {"origin": [0, 0]}, {"rotation": [0, 1, 0]}, {"rotation": [0, 0, math.nan]},
            {"rotation": {"axis": "x", "angle": 90}}, {"inflate": 0.1}, {"rescale": True},
            {"stretch": [2, 1, 1]}, {"position": [1, 2, 3]}, {"custom_transform": {}},
        ):
            model = flat()
            model["elements"][0].update(change)
            with self.subTest(change=change), self.assertRaises(ValueError):
                check_joints(model, [self.pair], 0)

    def test_invalid_outliner_placements(self):
        group = {"uuid": "g", "origin": [0, 0, 0], "children": ["a"]}
        for roots in (
            ["a"], ["a", "b", "missing"], [group, "a", "b"], [group, dict(group, children=["b"])],
            [dict(group, uuid="a"), "b"], [dict(group, children="a"), "b"],
            [dict(group, children=[group]), "b"], [dict(group, scale=[1, 2, 1]), "b"],
        ):
            with self.subTest(roots=roots), self.assertRaises(ValueError):
                check_joints(dict(flat(), outliner=roots), [self.pair], 0)

    def test_separate_groups_require_unambiguous_definitions(self):
        model = nested(True)
        inner, outer = model["groups"]
        for groups in (
            [outer], [outer, inner, inner], [outer, inner, {"uuid": "b"}],
            [outer, inner, {"uuid": "orphan"}], [outer, dict(inner, reset=True)],
            [outer, dict(inner, rotation=[90])], [outer, dict(inner, translation=[1, 0, 0])],
        ):
            with self.subTest(groups=groups), self.assertRaises(ValueError):
                check_joints(dict(model, groups=groups), [self.pair], 0)
        model["outliner"][0]["rotation"] = [0, 0, 0]
        with self.assertRaises(ValueError):
            check_joints(model, [self.pair], 0)

    def test_not_a_supported_static_project(self):
        for model in (None, {}, {"elements": []}, dict(flat(), animations=[{}]),
                      dict(flat(), matrix=[]), dict(flat(), meta={"euler_order": "XYZ"}),
                      dict(flat(), meta={"model_format": "plugin_custom"}),
                      dict(flat(), meta={"format_version": "5.0"},
                           outliner=[{"uuid": "absent", "children": ["a", "b"]}])):
            with self.subTest(model=model), self.assertRaises(ValueError):
                check_joints(model, [self.pair], 0)

import unittest
from copy import deepcopy

from scripts.uv import check_uv


def face(uv, texture=0):
    return {'texture': texture, 'uv': uv}


def model(*cubes):
    return {
        'resolution': {'width': 8, 'height': 4},
        'textures': [{'uuid': 'atlas'}],
        'elements': [{'type': 'cube', 'faces': faces} for faces in cubes],
    }


class UVTests(unittest.TestCase):
    def test_touching_edges_corners_and_disabled_face(self):
        data = model({
            'north': face([0, 0, 2, 2]), 'south': face([8, 0, 2, 2]),
            'east': face([0, 4, 2, 2]), 'west': face([8, 4, 2, 2]),
            'up': {'texture': None},
        })
        self.assertEqual(check_uv(data), {'ok': True, 'faces': 4, 'overlaps': 0, 'issues': []})

    def test_reversed_hidden_overlap_by_uuid_is_read_only(self):
        data = model({'north': face([1, 1, 4, 3])}, {'west': face([5, 4, 3.99, 2], 'atlas')})
        data['elements'][1].update(visibility=False, export=False)
        before = deepcopy(data)
        result = check_uv(data)
        self.assertEqual(data, before)
        self.assertFalse(result['ok'])
        self.assertEqual((result['faces'], result['overlaps']), (2, 1))
        for path in ('textures[0]', 'elements[0].faces.north', 'elements[1].faces.west'):
            self.assertIn(path, result['issues'][0])

    def test_separate_textures_and_logical_sizes(self):
        data = model({'up': face([0, 0, 8, 4]), 'down': face([0, 0, 2, 9], 'other')})
        data['textures'][0].update(width=1, height=1)
        data['textures'].append({'uuid': 'other', 'uv_width': 2, 'uv_height': 9})
        self.assertTrue(check_uv(data)['ok'])
        data['textures'][1]['uv_width'] = 1
        result = check_uv(data)
        self.assertFalse(result['ok'])
        self.assertIn('faces.down', result['issues'][0])
        self.assertIn('textures[1]', result['issues'][0])

    def test_size_fallback_only_for_absent_fields(self):
        data = model({'up': face([0, 0, 9, 4])})
        texture = data['textures'][0]
        texture['uv_width'] = 9
        self.assertTrue(check_uv(data)['ok'])
        for value in (0, -1, None, '4', True, float('nan'), float('inf')):
            with self.subTest(value=value):
                texture['uv_height'] = value
                self.assertIn('textures[0]', check_uv(data)['issues'][0])
        del data['resolution']
        texture['uv_height'] = 4
        self.assertTrue(check_uv(data)['ok'])
        del texture['uv_height']
        self.assertFalse(check_uv(data)['ok'])

    def test_bad_references_are_not_disabled_or_indices(self):
        data = model({'up': face([0, 0, 1, 1]), 'down': {'uv': [2, 2, 3, 3]}})
        data['textures'].append({'uuid': 'atlas'})
        self.assertFalse(check_uv(data)['ok'])
        for ref in (False, True, -1, 2, 0.0, 'missing', 'atlas', [], {}):
            with self.subTest(ref=ref):
                data['elements'][0]['faces']['down']['texture'] = ref
                result = check_uv(data)
                self.assertFalse(result['ok'])
                self.assertIn('faces.down', result['issues'][0])
                self.assertEqual(result['faces'], 1)

    def test_empty_and_malformed_rectangles(self):
        for uv in (None, [], [1, 2, 3], [0, 0, 0, 1], [0, 1, 1, 1],
                   [False, 0, 1, 1], [0, '0', 1, 1], [0, 0, float('nan'), 1],
                   [0, 0, 1, float('inf')]):
            with self.subTest(uv=uv):
                result = check_uv(model({'up': face(uv), 'down': face([0, 0, 2, 2])}))
                self.assertFalse(result['ok'])
                self.assertIn('faces.up', result['issues'][0])
                self.assertEqual((result['faces'], result['overlaps']), (1, 0))

    def test_bounds_do_not_mask_overlap(self):
        for uv in ([1, 1, -0.01, 0], [0, -1, 1, 1], [9, 1, 0, 0], [0, 5, 1, 0]):
            with self.subTest(uv=uv):
                result = check_uv(model({'up': face(uv), 'down': face([0, 0, 2, 2])}))
                self.assertIn('out of bounds', result['issues'][0])
                self.assertEqual((result['faces'], result['overlaps']), (1, 1))

    def test_no_valid_faces(self):
        for data in (model(), model({}), model({'up': {'texture': None}})):
            result = check_uv(data)
            self.assertFalse(result['ok'])
            self.assertEqual(result['faces'], 0)
            self.assertIn('No valid', result['issues'][-1])

    def test_box_uv_and_non_rectangular_geometry(self):
        data = model({'up': face([0, 0, 1, 1])})
        data['meta'] = {'box_uv': True}
        self.assertIn('BoxUV', check_uv(data)['issues'][0])
        data['meta']['box_uv'] = False
        data['elements'][0]['box_uv'] = True
        self.assertIn('BoxUV', check_uv(data)['issues'][0])
        data['elements'][0]['type'] = 'mesh'
        self.assertIn('unsupported', check_uv(data)['issues'][0])

    def test_truncation_preserves_pair_count(self):
        result = check_uv(model(*[{'up': face([0, 0, 1, 1])} for _ in range(20)]))
        self.assertEqual(result['overlaps'], 190)
        self.assertLessEqual(len(result['issues']), 31)
        self.assertIn('omitted', result['issues'][-1])

    def test_wrong_container_types(self):
        for data in ([], {'elements': {}}, {'textures': [None]}, {'resolution': []}):
            with self.assertRaises(ValueError):
                check_uv(data)

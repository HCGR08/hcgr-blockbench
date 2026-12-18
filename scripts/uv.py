"""Read-only checks for rectangular per-face UVs in an unpacked .bbmodel."""

from collections import defaultdict
from math import isfinite

_MAX_DETAILS = 30


def _number(value):
    return type(value) is int or (type(value) is float and isfinite(value))


def _intersections(rects):
    # Sorted left edges let us stop at the first disjoint or touching edge.
    rects.sort()
    for i, (_, right, top, bottom, first) in enumerate(rects):
        for j in range(i + 1, len(rects)):
            left, _, y1, y2, second = rects[j]
            if left >= right:
                break
            if top < y2 and y1 < bottom:
                yield first, second


def check_uv(model: dict) -> dict:
    """Count in-bounds faces and intersecting pairs, including hidden cubes.

    All resolved positive rectangles participate in the pair check, even if
    out of bounds. Only the first 30 problems are detailed.
    """
    if not isinstance(model, dict):
        raise ValueError('Expected a .bbmodel object')
    meta = model.get('meta', {})
    resolution = model.get('resolution', {})
    if not isinstance(meta, dict) or not isinstance(resolution, dict):
        raise ValueError('meta and resolution must be objects')
    for key in ('textures', 'elements'):
        items = model.get(key, [])
        if not isinstance(items, list) or not all(isinstance(v, dict) for v in items):
            raise ValueError(f'{key} must be an array of objects')

    issues = []

    def report(message):
        if len(issues) < _MAX_DETAILS:
            issues.append(message)
        elif len(issues) == _MAX_DETAILS:
            issues.append('Further issues omitted.')

    uuids = {}
    sizes = []
    for i, texture in enumerate(model.get('textures', [])):
        uuid = texture.get('uuid')
        if isinstance(uuid, str) and uuid:
            uuids[uuid] = i if uuid not in uuids else None
        width = texture.get('uv_width', resolution.get('width'))
        height = texture.get('uv_height', resolution.get('height'))
        if all(_number(n) and n > 0 for n in (width, height)):
            sizes.append((width, height))
        else:
            report(f'textures[{i}]: invalid UV size (uv_width/uv_height or resolution)')
            sizes.append(None)

    rects = defaultdict(list)
    valid = 0
    for i, cube in enumerate(model.get('elements', [])):
        path = f'elements[{i}]'
        if cube.get('type', 'cube') != 'cube':
            if 'faces' in cube:
                report(f'{path}: unsupported non-cube faces')
            continue
        if cube.get('box_uv', meta.get('box_uv', False)):
            report(f'{path}: BoxUV requires conversion to per-face UV')
            continue
        faces = cube.get('faces')
        if not isinstance(faces, dict) or not faces:
            report(f'{path}.faces: missing or empty faces')
            continue
        for side, face in faces.items():
            where = f'{path}.faces.{str(side)[:32]}'
            if not isinstance(face, dict):
                report(f'{where}: invalid face')
                continue
            ref = face.get('texture', False)
            if ref is None:
                continue
            if ref is False:
                report(f'{where}: unbound texture')
                continue
            index = uuids.get(ref) if isinstance(ref, str) else ref
            if type(index) is not int or not 0 <= index < len(sizes):
                report(f'{where}: invalid or ambiguous texture reference')
                continue
            uv = face.get('uv')
            if not isinstance(uv, list) or len(uv) != 4 or not all(map(_number, uv)):
                report(f'{where}: UV must contain four finite numbers')
                continue
            u1, v1, u2, v2 = uv
            left, right = sorted((u1, u2))
            top, bottom = sorted((v1, v2))
            if left == right or top == bottom:
                report(f'{where}: empty UV rectangle')
                continue
            rects[index].append((left, right, top, bottom, where))
            if sizes[index] is None:
                continue
            width, height = sizes[index]
            if left < 0 or top < 0 or right > width or bottom > height:
                report(f'{where}: UV out of bounds for textures[{index}]')
            else:
                valid += 1

    if not valid:
        report('No valid textured UV faces')
    overlaps = 0
    for index, group in rects.items():
        for first, second in _intersections(group):
            overlaps += 1
            report(f'textures[{index}]: UV overlap between {first} and {second}')
    return {'ok': not issues, 'faces': valid, 'overlaps': overlaps, 'issues': issues}

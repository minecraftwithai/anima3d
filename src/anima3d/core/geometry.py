"""Transforms and box measures shared by the motion, the drawing and the checks."""

import math
from collections.abc import Mapping, Sequence

import numpy as np
from numpy.typing import NDArray

from anima3d.domain.base import ONE, ZERO, Matrix, Vec3
from anima3d.domain.model import Bone, Cube, Model

type Points = NDArray[np.float64]
"""Points as ``(n, 3)``."""
type Box = tuple[Points, Points]
"""Lowest and highest corner of an axis-aligned box."""

LAYER_DISTANCE = 1.0
"""An outer layer is at most this much larger than the part it covers, on every side."""
TOUCH_DISTANCE = 0.5
"""Boxes closer than this (pixels) are in contact."""


def rotation_matrix(degrees: Vec3) -> Matrix:
    """Turn around x, then y, then z (``Rz · Ry · Rx``, Blockbench's order), as 4x4."""
    rx, ry, rz = (math.radians(angle) for angle in degrees)
    cx, sx, cy, sy, cz, sz = (f(a) for a in (rx, ry, rz) for f in (math.cos, math.sin))
    out = np.eye(4)
    out[:3, :3] = [
        [cz * cy, cz * sy * sx - sz * cx, cz * sy * cx + sz * sx],
        [sz * cy, sz * sy * sx + cz * cx, sz * sy * cx - cz * sx],
        [-sy, cy * sx, cy * cx],
    ]
    return out


def around(origin: Vec3, rotation: Vec3, position: Vec3 = ZERO, scale: Vec3 = ONE) -> Matrix:
    """Scale and turn around ``origin``, then move by ``position``."""
    out = rotation_matrix(rotation)
    out[:3, :3] *= np.array(scale)
    pivot = np.array(origin)
    out[:3, 3] = pivot + np.array(position) - out[:3, :3] @ pivot
    return out


def apply(matrix: Matrix, points: Points) -> Points:
    """Transform ``(n, 3)`` points."""
    moved: Points = points @ matrix[:3, :3].T + matrix[:3, 3]
    return moved


def rest_matrices(model: Model) -> dict[str, Matrix]:
    """Where each part is when nothing is animated."""
    out: dict[str, Matrix] = {}
    for bone in model.bones:
        own = around(bone.origin, bone.rotation)
        out[bone.name] = own if bone.parent is None else out[bone.parent] @ own
    return out


def cube_corners(cube: Cube) -> Points:
    """The eight corners of a box, with its own rotation, before the part's transform."""
    corners = np.array(
        [
            (x, y, z)
            for x in (cube.start[0], cube.end[0])
            for y in (cube.start[1], cube.end[1])
            for z in (cube.start[2], cube.end[2])
        ]
    )
    if any(cube.rotation):
        corners = apply(around(cube.origin, cube.rotation), corners)
    return corners


def bone_corners(bone: Bone) -> Points:
    """The corners of every box of a part (empty for a pivot without boxes)."""
    if not bone.cubes:
        return np.zeros((0, 3))
    return np.concatenate([cube_corners(cube) for cube in bone.cubes])


def bounds(points: Points) -> Box:
    """Lowest and highest corner around ``points``."""
    return points.min(axis=0), points.max(axis=0)


def bone_boxes(bone: Bone, matrix: Matrix) -> list[Box]:
    """The axis-aligned bounds of each box of a part, after ``matrix``."""
    return [bounds(apply(matrix, cube_corners(cube))) for cube in bone.cubes]


def gap(first: Sequence[Box], second: Sequence[Box]) -> float:
    """Shortest distance between two sets of boxes (0 when they touch or overlap)."""
    best = math.inf
    for low_a, high_a in first:
        for low_b, high_b in second:
            apart = np.maximum(np.maximum(low_a - high_b, low_b - high_a), 0.0)
            best = min(best, float(np.linalg.norm(apart)))
    return best


def in_contact(first: Sequence[Box], second: Sequence[Box]) -> bool:
    """Whether two parts share a surface (and not only an edge)."""
    for low_a, high_a in first:
        for low_b, high_b in second:
            shared = np.minimum(high_a, high_b) - np.maximum(low_a, low_b)
            if shared.min() >= -TOUCH_DISTANCE and np.sort(shared)[1] > TOUCH_DISTANCE:
                return True
    return False


def covers(outer: Box, inner: Box) -> bool:
    """Whether a box is an outer layer of another (a hat over a head)."""
    around_it = (inner[0] - outer[0], outer[1] - inner[1])
    return all(side.min() >= 0 and side.max() <= LAYER_DISTANCE for side in around_it)


def contacts(model: Model) -> dict[str, tuple[str, ...]]:
    """The parts each part is in contact with at rest."""
    rest = rest_matrices(model)
    boxes: Mapping[str, list[Box]] = {b.name: bone_boxes(b, rest[b.name]) for b in model.bones}
    return {
        name: tuple(
            other for other in boxes if other != name and in_contact(boxes[name], boxes[other])
        )
        for name in boxes
    }

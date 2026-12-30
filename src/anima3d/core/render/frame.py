"""Draw one posed model: orthographic projection with a depth buffer (SPEC-004).

Every face is sampled densely, each point is moved by its part and projected, and the closest
point wins each pixel. The light depends on where the turned face looks, as in the game: up 1.0,
front and back 0.8, sides 0.6, down 0.5.
"""

import math
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, replace

import numpy as np
from numpy.typing import NDArray

from anima3d.core.geometry import Points, apply, around, bone_corners
from anima3d.domain.base import Matrix, RGBAImage
from anima3d.domain.model import Cube, CubeFace, FaceUV, Model

type Pose3D = Mapping[str, Matrix]
type RGB = tuple[int, int, int]

SKY: RGB = (188, 198, 208)
UNDER: RGB = (150, 132, 112)
GROUND_LINE: RGB = (92, 74, 56)
FLOOR: tuple[RGB, RGB] = ((142, 164, 118), (130, 152, 108))
FLOOR_TILE = 16
FLOOR_REACH = 8
"""Pixels of floor drawn around the movement."""
_SIDE_LIGHT, _FRONT_LIGHT, _UP_LIGHT, _DOWN_LIGHT = 0.6, 0.8, 1.0, 0.5
_OVERSAMPLE = 1.5

_NORMALS: dict[CubeFace, tuple[float, float, float]] = {
    CubeFace.NORTH: (0, 0, -1),
    CubeFace.SOUTH: (0, 0, 1),
    CubeFace.EAST: (1, 0, 0),
    CubeFace.WEST: (-1, 0, 0),
    CubeFace.UP: (0, 1, 0),
    CubeFace.DOWN: (0, -1, 0),
}
_RIGHT_ANGLE = 90


@dataclass(frozen=True)
class View:
    """Where the model is seen from.

    ``yaw`` 0 faces the mob, 90 shows its right side (its front points to the right of the
    image); ``pitch`` above 0 looks from above.
    """

    label: str
    yaw: float
    pitch: float = 0.0

    @property
    def axes(self) -> NDArray[np.float64]:
        """Rows: the image's right, the image's up and the direction to the viewer."""
        yaw, pitch = math.radians(self.yaw), math.radians(self.pitch)
        sy, cy, sp, cp = math.sin(yaw), math.cos(yaw), math.sin(pitch), math.cos(pitch)
        return np.array([[-cy, 0, -sy], [-sy * sp, cp, cy * sp], [sy * cp, sp, -cy * cp]])


FRONT = View("FRONT", 0)
SIDE = View("SIDE", 90)
BACK = View("BACK", 180)
CORNER = View("3/4", 40, 22)


@dataclass(frozen=True)
class Camera:
    """A fixed camera: the same for every frame, so the movement is not hidden by it."""

    view: View
    scale: float
    left: float
    top: float
    width: int
    height: int
    floor: tuple[float, float, float, float] = (0, 0, 0, 0)
    """``(x0, z0, x1, z1)`` of the floor drawn when seen from above."""


def fit_camera(
    model: Model, poses: Sequence[Pose3D], view: View, width: int, height: int
) -> Camera:
    """A camera that shows every pose and the ground inside ``width`` x ``height`` pixels."""
    corners = {bone.name: bone_corners(bone) for bone in model.bones if bone.cubes}
    points = np.concatenate([apply(pose[n], c) for pose in poses for n, c in corners.items()])
    low, high = points.min(axis=0) - FLOOR_REACH, points.max(axis=0) + FLOOR_REACH
    floor = (float(low[0]), float(low[2]), float(high[0]), float(high[2]))
    if view.pitch:
        ground = [(x, 0.0, z) for x in (low[0], high[0]) for z in (low[2], high[2])]
    else:
        ground = [(float(points[:, 0].mean()), 0.0, float(points[:, 2].mean()))]
    seen = np.concatenate([points, np.array(ground)]) @ view.axes.T
    x0, x1 = float(seen[:, 0].min()), float(seen[:, 0].max())
    y0, y1 = float(seen[:, 1].min()), float(seen[:, 1].max())
    margin = 1.0
    span_x, span_y = x1 - x0 + 2 * margin, y1 - y0 + 2 * margin
    scale = min(width / span_x, height / span_y)
    return Camera(
        view=view,
        scale=scale,
        left=(x0 + x1) / 2 - width / scale / 2,
        top=y1 + margin,
        width=width,
        height=max(1, min(height, math.ceil(span_y * scale))),
        floor=floor,
    )


def rescaled(camera: Camera, scale: float) -> Camera:
    """The same camera with another (smaller) scale, keeping the center and the top."""
    height = max(1, math.ceil(camera.height * scale / camera.scale))
    left = camera.left + camera.width / camera.scale / 2 - camera.width / scale / 2
    return replace(camera, scale=scale, left=left, height=height)


def _face_points(cube: Cube, face: CubeFace, a: Points, b: Points) -> Points:
    """Points of a face; ``a`` goes right and ``b`` down, from 0 to 1, seen from outside."""
    (x0, y0, z0), (x1, y1, z1) = cube.start, cube.end
    match face:
        case CubeFace.NORTH:
            xyz = (x1 - a * (x1 - x0), y1 - b * (y1 - y0), np.full_like(a, z0))
        case CubeFace.SOUTH:
            xyz = (x0 + a * (x1 - x0), y1 - b * (y1 - y0), np.full_like(a, z1))
        case CubeFace.EAST:
            xyz = (np.full_like(a, x1), y1 - b * (y1 - y0), z1 - a * (z1 - z0))
        case CubeFace.WEST:
            xyz = (np.full_like(a, x0), y1 - b * (y1 - y0), z0 + a * (z1 - z0))
        case CubeFace.UP:
            xyz = (x0 + a * (x1 - x0), np.full_like(a, y1), z0 + b * (z1 - z0))
        case CubeFace.DOWN:
            xyz = (x0 + a * (x1 - x0), np.full_like(a, y0), z1 - b * (z1 - z0))
    return np.stack(xyz, axis=-1)


def _face_size(cube: Cube, face: CubeFace) -> tuple[float, float]:
    w, h, d = (abs(b - a) for a, b in zip(cube.start, cube.end, strict=True))
    if face in (CubeFace.NORTH, CubeFace.SOUTH):
        return w, h
    return (d, h) if face in (CubeFace.EAST, CubeFace.WEST) else (w, d)


def _texels(atlas: RGBAImage, uv: FaceUV, a: Points, b: Points) -> RGBAImage:
    for _ in range(uv.rotation // _RIGHT_ANGLE % 4):
        a, b = b, 1 - a
    u0, v0, u1, v1 = uv.uv
    cols = np.clip(np.floor(u0 + (u1 - u0) * a), 0, atlas.shape[1] - 1).astype(np.int64)
    rows = np.clip(np.floor(v0 + (v1 - v0) * b), 0, atlas.shape[0] - 1).astype(np.int64)
    texels: RGBAImage = atlas[rows, cols]
    return texels


@dataclass(frozen=True)
class _Patch:
    """The visible samples of one face, before the part moves."""

    bone: str
    points: Points
    colors: RGBAImage
    normal: Points


class Renderer:
    """Draws one model in many poses; the texture is sampled only once."""

    def __init__(self, model: Model, atlas: RGBAImage, scale: float, stretch: float = 1.0) -> None:
        """Sample the model.

        Args:
            model: The model.
            atlas: Its texture.
            scale: Largest camera scale that will be used.
            stretch: Largest size a part is animated to (more samples, so no holes appear).
        """
        density = scale * _OVERSAMPLE * max(stretch, 1.0)
        self._patches = [
            patch
            for bone in model.bones
            for cube in bone.cubes
            for patch in _sample_cube(bone.name, cube, atlas, density)
        ]

    def draw(self, pose: Pose3D, camera: Camera) -> RGBAImage:
        """One frame, opaque, with the ground."""
        out, depth = _background(camera)
        axes = camera.view.axes
        flats, depths, colors = [], [], []
        for patch in self._patches:
            matrix = pose[patch.bone]
            seen = apply(matrix, patch.points) @ axes.T
            cols = np.floor((seen[:, 0] - camera.left) * camera.scale).astype(np.int64)
            rows = np.floor((camera.top - seen[:, 1]) * camera.scale).astype(np.int64)
            inside = (cols >= 0) & (cols < camera.width) & (rows >= 0) & (rows < camera.height)
            flats.append((rows * camera.width + cols)[inside])
            depths.append(seen[inside, 2])
            light = _light(matrix, patch.normal)
            colors.append(np.rint(patch.colors[inside, :3] * light).astype(np.uint8))
        flat, near = np.concatenate(flats), np.concatenate(depths)
        order = np.argsort(near, kind="stable")
        order = order[near[order] >= depth.ravel()[flat[order]]]
        # Farthest first: the last (closest) point written to a pixel stays.
        out.reshape(-1, 4)[flat[order], :3] = np.concatenate(colors)[order]
        return out


def _light(matrix: Matrix, normal: Points) -> float:
    # Normals follow the inverse transpose, so squashed parts keep the right light.
    turned = np.linalg.inv(matrix[:3, :3]).T @ normal
    x, y, z = (turned / np.linalg.norm(turned)) ** 2
    vertical = _UP_LIGHT if turned[1] > 0 else _DOWN_LIGHT
    return float(x * _SIDE_LIGHT + y * vertical + z * _FRONT_LIGHT)


def _sample_cube(bone: str, cube: Cube, atlas: RGBAImage, density: float) -> list[_Patch]:
    own = around(cube.origin, cube.rotation)
    patches = []
    for face, uv in cube.faces.items():
        across, down = _face_size(cube, face)
        if not across or not down:
            continue
        n, m = (max(1, math.ceil(side * density)) for side in (across, down))
        a, b = np.meshgrid((np.arange(n) + 0.5) / n, (np.arange(m) + 0.5) / m)
        texels = _texels(atlas, uv, a.ravel(), b.ravel())
        keep = texels[:, 3] > 0
        if keep.any():
            points = apply(own, _face_points(cube, face, a.ravel()[keep], b.ravel()[keep]))
            normal = own[:3, :3] @ np.array(_NORMALS[face], dtype=np.float64)
            patches.append(_Patch(bone, points, texels[keep], normal))
    return patches


def _background(camera: Camera) -> tuple[RGBAImage, NDArray[np.float64]]:
    """The sky and the ground, and how close they are (parts under the floor are hidden)."""
    out = np.empty((camera.height, camera.width, 4), dtype=np.uint8)
    out[:] = (*SKY, 255)
    depth = np.full((camera.height, camera.width), -np.inf)
    ups = camera.top - (np.arange(camera.height) + 0.5) / camera.scale
    if not camera.view.pitch:
        out[ups < 0] = (*UNDER, 255)
        line = min(max(math.floor(camera.top * camera.scale), 0), camera.height - 1)
        out[line] = (*GROUND_LINE, 255)
        return out, depth
    right, up, near = camera.view.axes
    rights = camera.left + (np.arange(camera.width) + 0.5) / camera.scale
    r, u = np.meshgrid(rights, ups)
    n = -u * up[1] / near[1]  # where the line of sight meets y = 0
    x = r * right[0] + u * up[0] + n * near[0]
    z = r * right[2] + u * up[2] + n * near[2]
    x0, z0, x1, z1 = camera.floor
    on = (x >= x0) & (x <= x1) & (z >= z0) & (z <= z1)
    odd = (np.floor(x / FLOOR_TILE) + np.floor(z / FLOOR_TILE)).astype(np.int64) % 2
    out[on, :3] = np.array(FLOOR, dtype=np.uint8)[odd[on]]
    depth[on] = n[on]
    return out, depth

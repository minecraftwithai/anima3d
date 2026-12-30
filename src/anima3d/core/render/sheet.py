"""Filmstrips for the AI, pose sheets and GIF frames for the user (SPEC-004)."""

import itertools
import math
from collections.abc import Sequence

import numpy as np

from anima3d.core.motion.motion import Motion
from anima3d.core.render.font import GLYPH_HEIGHT, text_mask
from anima3d.core.render.frame import (
    BACK,
    CORNER,
    FRONT,
    RGB,
    SIDE,
    Camera,
    Pose3D,
    Renderer,
    fit_camera,
    rescaled,
)
from anima3d.domain.animation import AnimationSpec
from anima3d.domain.base import RGBAImage
from anima3d.domain.model import Model

MAX_WIDTH = 1024
DEFAULT_FRAMES = 8
MAX_FRAMES = 12
"""Frames in one filmstrip image; longer animations get more images."""
FRAMES_PER_ROW = 6
GIF_FPS = 25
GIF_SPEEDS = (10, 20, 25, 50)
"""Frames per second with an exact duration in the GIF format."""
END_PAUSE = 0.5
"""Seconds a GIF that does not loop rests on its last frame."""
_CELL_HEIGHT = 230
_GIF_SIZE = 320
_SHEET_CELL = 340
_GAP = 4
_TEXT = 2
_LABEL_HEIGHT = GLYPH_HEIGHT * _TEXT + 6
_PAPER: RGB = (44, 48, 54)
_INK: RGB = (170, 176, 184)
_KEY_PAPER: RGB = (240, 196, 80)
_KEY_INK: RGB = (30, 30, 30)
_FIT_RATE = 25


def frame_times(spec: AnimationSpec, frames: int = DEFAULT_FRAMES) -> list[tuple[float, bool]]:
    """The instants of a filmstrip as ``(time, is a written pose)``.

    Every written pose is there; the others go to the middle of the widest stretches.
    """
    written = {pose.time for pose in spec.poses}
    times = sorted(written | {0.0} | (set() if spec.loop == "loop" else {spec.length}))
    while len(times) < frames:
        edges = [*times, spec.length] if times[-1] < spec.length else times
        widths = [round(b - a, 6) for a, b in itertools.pairwise(edges)]
        if not widths:
            break
        widest = widths.index(max(widths))
        times.insert(widest + 1, (edges[widest] + edges[widest + 1]) / 2)
    return [(time, time in written) for time in times]


def _stretch(poses: Sequence[Pose3D]) -> float:
    """Largest size any part reaches."""
    return max(
        float(np.linalg.norm(matrix[:3, :3], axis=0).max())
        for pose in poses
        for matrix in pose.values()
    )


def _write(out: RGBAImage, text: str, spot: tuple[int, int], width: int, *, key: bool) -> None:
    row, col = spot
    paper, ink = (_KEY_PAPER, _KEY_INK) if key else (_PAPER, _INK)
    out[row : row + _LABEL_HEIGHT, col : col + width, :3] = paper
    mask = text_mask(text, _TEXT)[:, : width - 6]
    area = out[row + 3 : row + 3 + mask.shape[0], col + 4 : col + 4 + mask.shape[1]]
    area[mask, :3] = ink


def filmstrip(motion: Motion, atlas: RGBAImage, frames: int = DEFAULT_FRAMES) -> list[RGBAImage]:
    """The animation as still images: time goes right, then down.

    Each frame has its time and shows the mob from its side (front to the right) and, below, from
    the front. Written poses have a yellow label. The camera never moves.
    """
    model, spec = motion.model, motion.spec
    every = [motion.at(time) for time in motion.moments(_FIT_RATE)]
    chosen = frame_times(spec, frames)
    pages = [chosen[i : i + MAX_FRAMES] for i in range(0, len(chosen), MAX_FRAMES)]
    first = len(pages[0])
    columns = first if first <= FRAMES_PER_ROW else math.ceil(first / 2)
    cell = (MAX_WIDTH - _GAP) // columns - _GAP
    cell = min(cell, _CELL_HEIGHT)
    cameras = [fit_camera(model, every, view, cell, _CELL_HEIGHT) for view in (SIDE, FRONT)]
    scale = min(camera.scale for camera in cameras)
    cameras = [rescaled(camera, scale) for camera in cameras]
    renderer = Renderer(model, atlas, scale, _stretch(every))
    return [_page(motion, page, columns, cameras, renderer) for page in pages]


def _page(
    motion: Motion,
    moments: Sequence[tuple[float, bool]],
    columns: int,
    cameras: Sequence[Camera],
    renderer: Renderer,
) -> RGBAImage:
    labels = {pose.time: pose.label for pose in motion.spec.poses if pose.label}
    cell = cameras[0].width
    block = _LABEL_HEIGHT + sum(camera.height + 1 for camera in cameras) + _GAP
    rows = math.ceil(len(moments) / columns)
    out = np.empty((rows * block + _GAP, columns * (cell + _GAP) + _GAP, 4), dtype=np.uint8)
    out[:] = (*_PAPER, 255)
    for index, (time, written) in enumerate(moments):
        top = _GAP + index // columns * block
        left = _GAP + index % columns * (cell + _GAP)
        text = f"{time:.2f}s {labels.get(time, '')}".strip()
        _write(out, text, (top, left), cell, key=written)
        top += _LABEL_HEIGHT
        pose = motion.at(time)
        for camera in cameras:
            out[top : top + camera.height, left : left + cell] = renderer.draw(pose, camera)
            top += camera.height + 1
    return out


def pose_sheet(model: Model, atlas: RGBAImage, pose: Pose3D) -> RGBAImage:
    """One still pose, larger, from the front, the side, the back and a corner."""
    views = (FRONT, SIDE, BACK, CORNER)
    width = (MAX_WIDTH - _GAP) // len(views) - _GAP
    cameras = [fit_camera(model, [pose], view, width, _SHEET_CELL) for view in views]
    scale = min(camera.scale for camera in cameras)
    cameras = [rescaled(camera, scale) for camera in cameras]
    renderer = Renderer(model, atlas, scale, _stretch([pose]))
    height = max(camera.height for camera in cameras)
    out = np.empty(
        (height + _LABEL_HEIGHT + 2 * _GAP, len(views) * (width + _GAP) + _GAP, 4), dtype=np.uint8
    )
    out[:] = (*_PAPER, 255)
    for index, camera in enumerate(cameras):
        left = _GAP + index * (width + _GAP)
        _write(out, camera.view.label, (_GAP, left), width, key=False)
        top = _GAP + _LABEL_HEIGHT
        out[top : top + camera.height, left : left + width] = renderer.draw(pose, camera)
    return out


def gif_frames(motion: Motion, atlas: RGBAImage, fps: int = GIF_FPS) -> list[RGBAImage]:
    """The animation seen from a corner, one image per ``1 / fps`` seconds.

    A loop does not repeat its first frame at the end; the others rest on the last pose.

    Raises:
        ValueError: ``fps`` has no exact duration in the GIF format.
    """
    if fps not in GIF_SPEEDS:
        msg = f"fps must be one of {GIF_SPEEDS}"
        raise ValueError(msg)
    model, spec = motion.model, motion.spec
    count = max(1, round(spec.length * fps))
    times = [index / fps for index in range(count)]
    if spec.loop != "loop":
        times.append(spec.length)
    poses = [motion.at(min(time, spec.length)) for time in times]
    camera = fit_camera(model, poses, CORNER, _GIF_SIZE, _GIF_SIZE)
    renderer = Renderer(model, atlas, camera.scale, _stretch(poses))
    images = [renderer.draw(pose, camera) for pose in poses]
    if spec.loop != "loop":
        images += [images[-1]] * round(END_PAUSE * fps)
    return images

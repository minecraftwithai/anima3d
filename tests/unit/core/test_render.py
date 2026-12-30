"""Frames, filmstrips and GIF frames (SPEC-004)."""

import time
from typing import Any

import numpy as np
import pytest

from anima3d.core.bbmodel.read import parse_bbmodel
from anima3d.core.geometry import rest_matrices
from anima3d.core.render.font import text_mask
from anima3d.core.render.frame import BACK, CORNER, FRONT, SIDE, Renderer, View, fit_camera
from anima3d.core.render.sheet import (
    MAX_WIDTH,
    filmstrip,
    frame_times,
    gif_frames,
    pose_sheet,
)
from conftest import GoldenCheck
from helpers.models import COLORS, encode, humanoid, part, project
from helpers.motions import motion, spec, walk

_, ATLAS = parse_bbmodel(humanoid())
KEY_PAPER = (240, 196, 80)


def color_rows(image: np.ndarray, color: tuple[int, ...], light: float) -> np.ndarray:
    wanted = np.rint(np.array(color) * light).astype(np.uint8)
    return np.flatnonzero((image[:, :, :3] == wanted).all(axis=2).any(axis=1))


def columns_of(image: np.ndarray, color: tuple[int, ...], light: float) -> np.ndarray:
    return color_rows(image.transpose(1, 0, 2), color, light)


def draw(view: View, data: dict[str, Any] | None = None) -> np.ndarray:
    model, atlas = parse_bbmodel(data or humanoid())
    rest = rest_matrices(model)
    camera = fit_camera(model, [rest], view, 200, 200)
    return Renderer(model, atlas, camera.scale).draw(rest, camera)


def test_rest_sheet(golden: GoldenCheck) -> None:  # CA1
    model, atlas = parse_bbmodel(humanoid())
    golden("rest_sheet", pose_sheet(model, atlas, rest_matrices(model)))


def test_walk_strip(golden: GoldenCheck) -> None:  # CA1
    golden("walk_strip", filmstrip(walk(), ATLAS)[0])


def test_views_show_the_right_side() -> None:  # CA1
    front, back, side = draw(FRONT), draw(BACK), draw(SIDE)
    # The mob's right arm is on the left of the image from the front, on the right from behind.
    arm, other = COLORS["right_arm"], COLORS["left_arm"]
    assert columns_of(front, arm, 0.8).max() < columns_of(front, other, 0.8).min()
    assert columns_of(back, arm, 0.8).min() > columns_of(back, other, 0.8).max()
    assert len(columns_of(side, arm, 0.6))
    assert not len(columns_of(side, other, 0.6))


def test_the_front_points_right_in_the_side_view() -> None:
    nose = project(
        part("head", [0, 0, 0], ([-4, 0, -4], [8, 8, 8])),
        part("nose", [0, 0, 0], ([-1, 3, -8], [2, 2, 4]), uv=[0, 32]),
        source=encode(_two_colors()),
    )
    side = draw(SIDE, nose)
    assert columns_of(side, (10, 200, 10), 0.6).min() > columns_of(side, (200, 10, 10), 0.6).max()


def _two_colors() -> np.ndarray:
    atlas = np.zeros((64, 64, 4), dtype=np.uint8)
    atlas[:32] = (200, 10, 10, 255)
    atlas[32:] = (10, 200, 10, 255)
    return atlas


def test_moving_up_moves_the_picture_and_not_the_ground() -> None:  # CA2
    model, atlas = parse_bbmodel(humanoid())
    up = motion(spec([{"time": 0, "bones": {"head": {"position": [0, 4, 0]}}}]))
    poses = [rest_matrices(model), up.at(0)]
    camera = fit_camera(model, poses, FRONT, 300, 300)
    renderer = Renderer(model, atlas, camera.scale)
    still, moved = (renderer.draw(pose, camera) for pose in poses)
    tops = [color_rows(image, COLORS["head"], 0.8).min() for image in (still, moved)]
    assert tops[0] - tops[1] == pytest.approx(4 * camera.scale, abs=1)
    line = (92, 74, 56)
    assert color_rows(still, line, 1).tolist() == color_rows(moved, line, 1).tolist()


@pytest.mark.parametrize("view", [FRONT, SIDE, CORNER])
def test_faces_have_no_holes(view: View) -> None:
    model, atlas = parse_bbmodel(project(part("box", [0, 0, 0], ([-8, 0, -8], [16, 16, 16]))))
    rest = rest_matrices(model)
    camera = fit_camera(model, [rest], view, 150, 150)
    image = Renderer(model, atlas, camera.scale).draw(rest, camera)
    painted = (image[:, :, 0].astype(int) - image[:, :, 2] > 40) & (image[:, :, 1] < 90)
    for row in painted:
        found = np.flatnonzero(row)
        assert len(found) == 0 or len(found) == found[-1] - found[0] + 1


def test_transparent_texels_show_what_is_behind() -> None:  # CA5
    atlas = _two_colors()
    atlas[:32, ::2] = 0
    data = project(
        part("cage", [0, 0, 0], ([-4, 0, -4], [8, 8, 8])),
        part("core", [0, 0, 0], ([-2, 2, -2], [4, 4, 4]), uv=[0, 32]),
        source=encode(atlas),
    )
    front = draw(FRONT, data)
    assert len(columns_of(front, (200, 10, 10), 0.8))
    assert len(columns_of(front, (10, 200, 10), 0.8))


def test_parts_under_the_floor_are_hidden_from_above() -> None:
    data = project(part("box", [0, 0, 0], ([-2, -3, -2], [4, 2, 4])))
    image = draw(CORNER, data)
    assert not ((image[:, :, 0] > 90) & (image[:, :, 1] < 90)).any()


def test_texture_rotation() -> None:
    atlas = np.zeros((64, 64, 4), dtype=np.uint8)
    atlas[:, :] = (200, 10, 10, 255)
    atlas[0:4, 0:8] = (10, 200, 10, 255)  # green on top of the face
    data = project(part("box", [0, 0, 0], ([-4, 0, -4], [8, 8, 8])), source=encode(atlas))
    element = data["elements"][0]
    element["box_uv"] = False
    element["faces"] = {"north": {"uv": [0, 0, 8, 8], "rotation": 90, "texture": 0}}
    front = draw(FRONT, data)
    green, red = (columns_of(front, c, 0.8) for c in ((10, 200, 10), (200, 10, 10)))
    assert green.min() > red.max()  # turned clockwise: the top goes to the right


# --------------------------------------------------------------------------- filmstrip


def test_every_written_pose_is_in_the_strip() -> None:  # CA3
    poses = [{"time": i / 30, "bones": {"head": {"rotation": [i, 0, 0]}}} for i in range(30)]
    many = spec(poses)
    chosen = frame_times(many)
    assert [t for t, written in chosen if written] == [p.time for p in many.poses]
    pages = filmstrip(motion(many), ATLAS)
    assert len(pages) == 3
    marked = sum(
        int((np.diff((row == KEY_PAPER).all(axis=1).astype(int)) == 1).sum())
        for page in pages
        for row in page[:, :, :3][_label_rows(page)]
    )
    assert marked == 30


def _label_rows(page: np.ndarray) -> list[int]:
    yellow = (page[:, :, :3] == KEY_PAPER).all(axis=2).any(axis=1)
    return np.flatnonzero(np.diff(yellow.astype(int), prepend=0) == 1).tolist()


def test_extra_frames_fill_the_widest_stretches() -> None:
    poses = [{"time": t, "bones": {}} for t in (0, 0.1)]
    assert [t for t, _ in frame_times(spec(poses), 4)] == pytest.approx([0, 0.1, 0.325, 0.55])
    held = frame_times(spec([{"time": 0.5, "bones": {}}], loop="hold"), 3)
    assert held == [(0.0, False), (0.5, True), (1.0, False)]


@pytest.mark.parametrize("count", [1, 5, 8, 12])
def test_strip_fits_the_width(count: int) -> None:
    poses = [{"time": i / 20, "bones": {}, "label": "ação ~ x"} for i in range(count)]
    (page,) = filmstrip(motion(spec(poses)), ATLAS)
    assert page.shape[1] <= MAX_WIDTH


def test_end_of_a_loop_is_shown_as_written() -> None:
    jump = motion(
        spec([{"time": t, "bones": {"head": {"position": [0, y, 0]}}} for t, y in ((0, 0), (1, 9))])
    )
    assert jump.at(1.0)["head"][1, 3] == pytest.approx(9)


# --------------------------------------------------------------------------- GIF


def test_gif_lasts_as_long_as_the_animation() -> None:  # CA4
    frames = gif_frames(walk(), ATLAS)
    assert len(frames) == 25
    assert not np.array_equal(frames[0], frames[-1])
    once = spec([{"time": 0, "bones": {}}, {"time": 1, "bones": {"head": {"scale": 2}}}])
    held = gif_frames(motion(once.model_copy(update={"loop": "hold"})), ATLAS, fps=10)
    assert len(held) == 10 + 1 + 5
    assert np.array_equal(held[-1], held[10])
    with pytest.raises(ValueError, match="fps"):
        gif_frames(walk(), ATLAS, fps=30)


def test_same_input_same_pixels() -> None:
    first, second = (filmstrip(walk(), ATLAS)[0] for _ in range(2))
    assert np.array_equal(first, second)


def test_labels_drop_accents() -> None:
    assert np.array_equal(text_mask("ação"), text_mask("ACAO"))
    assert text_mask("").shape == (5, 0)
    assert np.array_equal(text_mask("~"), text_mask("?"))


@pytest.mark.perf
def test_one_second_in_less_than_five() -> None:  # CA6
    start = time.perf_counter()
    filmstrip(walk(), ATLAS)
    gif_frames(walk(), ATLAS)
    assert time.perf_counter() - start < 5

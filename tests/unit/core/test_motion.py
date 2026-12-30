"""Tracks, curves and posed parts (SPEC-003)."""

import math
from typing import Any

import numpy as np
import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from anima3d.core.bbmodel.link import link_bones
from anima3d.core.bbmodel.read import parse_bbmodel
from anima3d.core.geometry import apply, rest_matrices
from anima3d.core.motion.tracks import (
    BAKE_LIMITS,
    Keyframe,
    Track,
    bake,
    build_tracks,
    pose_at,
    sample,
)
from anima3d.domain.animation import AnimationSpec
from anima3d.errors import SpecError
from helpers.models import UPPER, humanoid

EASES = ("smooth", "linear", "step", "ease_in", "ease_out")
MODEL = link_bones(parse_bbmodel(humanoid())[0], UPPER)


def animation(poses: list[dict[str, Any]], **changes: Any) -> AnimationSpec:
    return AnimationSpec.model_validate({"name": "a", "length": 1, "poses": poses} | changes)


def track(*keys: tuple[float, float, str]) -> Track:
    frames = [Keyframe(time=t, value=(v, 0, 0), ease=e) for t, v, e in keys]  # type: ignore[arg-type]
    return Track(bone="head", channel="rotation", keyframes=tuple(frames))


@st.composite
def tracks(draw: st.DrawFn, *, closed: bool = False) -> Track:
    times = draw(st.lists(st.integers(1, 40), min_size=1, max_size=6, unique=True))
    keys = [
        (t / 20, draw(st.floats(-180, 180)), draw(st.sampled_from(EASES)))
        for t in [0, *sorted(times)]
    ]
    if closed:
        keys[-1] = (keys[-1][0], keys[0][1], keys[-1][2])
    return track(*keys)


# --------------------------------------------------------------------------- directions (CA1)


@pytest.mark.parametrize(
    ("bone", "rotation", "axis", "sign"),
    [
        ("right_arm", (30, 0, 0), 2, -1),  # hanging: forward
        ("head", (30, 0, 0), 2, 1),  # upright: backward
        ("right_arm", (0, 0, 30), 0, 1),  # hanging: to its right
        ("head", (0, 0, 30), 0, -1),  # upright: to its left
    ],
)
def test_directions(bone: str, rotation: tuple[int, ...], axis: int, sign: int) -> None:
    spec = animation([{"time": 0, "bones": {bone: {"rotation": rotation}}}])
    matrix = pose_at(build_tracks(spec, MODEL), MODEL, 0, loop=True)[bone]
    pivot = np.array(MODEL.bone(bone).origin)
    tip = pivot + (np.array([0, -10, 0]) if bone == "right_arm" else np.array([0, 8, 0]))
    assert np.sign(apply(matrix, tip[None])[0] - tip)[axis] == sign


def test_y_turns_the_face_to_the_left() -> None:
    spec = animation([{"time": 0, "bones": {"head": {"rotation": [0, 30, 0]}}}])
    matrix = pose_at(build_tracks(spec, MODEL), MODEL, 0, loop=True)["head"]
    nose = np.array([[0.0, 28.0, -4.0]])
    assert apply(matrix, nose)[0, 0] < -1


# --------------------------------------------------------------------------- hierarchy (CA2)


def test_linked_parts_follow_the_body() -> None:
    spec = animation([{"time": 0, "bones": {"body": {"rotation": [-30, 0, 0]}}}])
    loose, _ = parse_bbmodel(humanoid())
    for model, follows in ((MODEL, True), (loose, False)):
        moved = pose_at(build_tracks(spec, model), model, 0, loop=True)
        rest = rest_matrices(model)
        assert np.allclose(moved["head"], rest["head"]) is not follows
        assert np.allclose(moved["right_leg"], rest["right_leg"])


def test_scale_and_position_are_inherited() -> None:
    spec = animation([{"time": 0, "bones": {"body": {"position": [0, 5, 0], "scale": 2}}}])
    moved = pose_at(build_tracks(spec, MODEL), MODEL, 0, loop=True)
    # Head top at rest: 8 above the pivot shared with the body (y = 24).
    assert np.allclose(apply(moved["head"], np.array([[0.0, 32.0, 0.0]])), [[0, 24 + 16 + 5, 0]])


# --------------------------------------------------------------------------- curves


@given(tracks())
def test_keyframes_are_exact(item: Track) -> None:  # CA3
    for key in item.keyframes:
        assert sample(item, key.time, loop=False) == pytest.approx(key.value)


def test_smooth_values_checked_by_hand() -> None:  # CA4
    item = track((0, 0, "smooth"), (1, 10, "smooth"), (2, 0, "smooth"), (3, 0, "smooth"))
    # Middle: (-p0 + 9 p1 + 9 p2 - p3) / 16.
    assert sample(item, 1.5, loop=False)[0] == pytest.approx((-0 + 90 + 0 - 0) / 16)
    # At the start the missing neighbor is the first keyframe itself.
    assert sample(item, 0.5, loop=False)[0] == pytest.approx((-0 + 0 + 90 - 0) / 16)
    closed = track((0, 0, "smooth"), (1, 10, "smooth"), (2, 4, "smooth"), (3, 0, "smooth"))
    # In a loop, the neighbor before the first is the last but one (4).
    assert sample(closed, 0.5, loop=True)[0] == pytest.approx((-4 + 0 + 90 - 4) / 16)
    assert sample(closed, 2.5, loop=True)[0] == pytest.approx((-10 + 36 + 0 - 10) / 16)


@pytest.mark.parametrize(
    ("ease", "quarter"), [("linear", 2.5), ("step", 0), ("ease_in", 0.625), ("ease_out", 4.375)]
)
def test_other_eases(ease: str, quarter: float) -> None:
    item = track((0, 0, ease), (1, 10, "linear"))
    assert sample(item, 0.25, loop=False)[0] == pytest.approx(quarter)


@given(tracks(closed=True), st.floats(0, 1))
def test_a_loop_repeats(item: Track, share: float) -> None:  # CA5
    length = item.keyframes[-1].time
    first = sample(item, share * length, loop=True)
    again = sample(item, share * length + length, loop=True)
    if all(key.ease != "step" for key in item.keyframes):
        assert again == pytest.approx(first, abs=1e-3)


def test_loop_is_closed_and_starts_at_rest_when_not_told() -> None:  # SPEC-001 CA3
    spec = animation([{"time": 0.5, "bones": {"head": {"rotation": [20, 0, 0], "scale": 2}}}])
    by_channel = {t.channel: t.keyframes for t in build_tracks(spec, MODEL)}
    assert [k.value for k in by_channel["rotation"]] == [(0, 0, 0), (20, 0, 0), (0, 0, 0)]
    assert [k.value for k in by_channel["scale"]] == [(1, 1, 1), (2, 2, 2), (1, 1, 1)]
    held = animation([{"time": 0.5, "bones": {"head": {"rotation": [20, 0, 0]}}}], loop="hold")
    (only,) = build_tracks(held, MODEL)
    assert [k.time for k in only.keyframes] == [0, 0.5]
    assert sample(only, 0.9, loop=False) == (20, 0, 0)


def test_pose_ease_wins_over_part_and_animation() -> None:
    poses = [
        {"time": 0, "bones": {"head": {"rotation": [0, 0, 0]}}, "ease": "step"},
        {"time": 0.5, "bones": {"head": {"rotation": [9, 0, 0]}}},
    ]
    (item,) = build_tracks(animation(poses, overrides={"head": "ease_in"}), MODEL)
    assert [key.ease for key in item.keyframes[:2]] == ["step", "ease_in"]


def test_empty_poses_leave_the_model_at_rest() -> None:  # CA6
    built = build_tracks(animation([{"time": 0, "bones": {}}]), MODEL)
    assert built == ()
    moved = pose_at(built, MODEL, 0.3, loop=True)
    assert all(np.allclose(moved[k], v) for k, v in rest_matrices(MODEL).items())


def test_unknown_parts_list_the_valid_ones() -> None:
    with pytest.raises(SpecError, match=r"no part 'tail'.*use one of .*head"):
        build_tracks(animation([{"time": 0, "bones": {"tail": {}}}]), MODEL)
    with pytest.raises(SpecError, match="overrides"):
        build_tracks(animation([{"time": 0, "bones": {}}], overrides={"tail": "step"}), MODEL)


# --------------------------------------------------------------------------- bake (CA7)


@settings(deadline=None, max_examples=60)
@given(tracks())
def test_bake_stays_close(item: Track) -> None:
    baked = bake(item, loop=False)
    assert {k.ease for k in baked.keyframes} in ({"smooth"}, {"linear"}, {"step"}) or {
        k.ease for k in baked.keyframes
    } == {"linear", "step"}
    end = item.keyframes[-1].time
    for time in np.linspace(0, end, 173):
        real, near = sample(item, time, loop=False), sample(baked, time, loop=False)
        assert math.dist(real, near) <= BAKE_LIMITS["rotation"]


def test_pure_tracks_are_not_baked() -> None:
    item = track((0, 0, "smooth"), (1, 10, "smooth"), (2, 0, "linear"))
    assert [k.time for k in bake(item, loop=False).keyframes] == [0, 1, 2]
    assert {k.ease for k in bake(item, loop=False).keyframes} == {"smooth"}

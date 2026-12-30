"""The animation spec (SPEC-001)."""

from typing import Any

import pytest
from hypothesis import given
from hypothesis import strategies as st
from pydantic import ValidationError

from anima3d.domain.animation import AnimationSet, AnimationSpec, Pose, mirror_name, mirror_pose

numbers = st.floats(-360, 360, allow_nan=False)
vectors = st.tuples(numbers, numbers, numbers)
bones = st.sampled_from(["left_arm", "right_arm", "head", "arm_left", "leftLeg", "rightLeg"])
poses = st.builds(
    Pose,
    time=st.floats(0, 5),
    bones=st.dictionaries(
        bones, st.fixed_dictionaries({"rotation": vectors, "position": vectors}), max_size=4
    ),
)


def spec(**changes: Any) -> AnimationSpec:
    data = {
        "name": "walk",
        "length": 1.0,
        "poses": [{"time": 0, "bones": {"head": {"rotation": [10, 0, 0]}}}],
    }
    return AnimationSpec.model_validate(data | changes)


def test_mirror_half_swaps_sides_and_signs() -> None:  # CA1
    walk = spec(
        mirror_half=True,
        poses=[
            {
                "time": 0,
                "bones": {
                    "right_leg": {"rotation": [30, 5, 2], "position": [1, 2, 3]},
                    "left_leg": {"rotation": [-30, 0, 0]},
                },
            },
            {"time": 0.25, "bones": {"body": {"position": [0, -1, 0]}}},
        ],
    )
    full = walk.full_poses()
    assert [p.time for p in full] == [0, 0.25, 0.5, 0.75]
    half = full[2].bones
    assert half["left_leg"].rotation == (30, -5, -2)
    assert half["left_leg"].position == (-1, 2, 3)
    assert half["right_leg"].rotation == (-30, 0, 0)
    assert full[3].bones["body"].position == (0, -1, 0)


@given(poses)
def test_mirroring_twice_gives_the_pose_back(pose: Pose) -> None:  # CA2
    assert mirror_pose(mirror_pose(pose)) == pose


@pytest.mark.parametrize(
    ("name", "other"),
    [
        ("left_arm", "right_arm"),
        ("front_left_leg", "front_right_leg"),
        ("wing_right", "wing_left"),
        ("rightWing", "leftWing"),
        ("LeftWing", "RightWing"),
        ("head", "head"),
        ("bright_eye", "bright_eye"),
        ("leftover", "leftover"),
    ],
)
def test_sides_are_whole_words(name: str, other: str) -> None:
    assert mirror_name(name) == other


@pytest.mark.parametrize(
    ("changes", "words"),
    [
        ({"poses": [{"time": 1.5, "bones": {}}]}, "after the end"),
        ({"poses": [{"time": 0.5, "bones": {}}, {"time": 0.5, "bones": {}}]}, "single pose"),
        ({"poses": [{"time": 0, "bones": {"head": {"scale": 0}}}]}, "greater than 0"),
        ({"poses": [{"time": 0, "bones": {"head": {"scale": [1, -1, 1]}}}]}, "greater than 0"),
        ({"poses": [{"time": 0.5, "bones": {}}], "mirror_half": True}, "below 0.5"),
        ({"mirror_half": True, "loop": "once"}, "loop='loop'"),
        ({"poses": []}, "poses"),
        ({"length": 31}, "length"),
        ({"name": "Walk!"}, "name"),
        ({"poses": [{"time": 0, "bones": {"head": {"rotatoin": [0, 0, 0]}}}]}, "rotatoin"),
    ],
)
def test_mistakes_say_what_to_fix(changes: dict[str, Any], words: str) -> None:  # CA4
    with pytest.raises(ValidationError, match=words):
        spec(**changes)


def test_repeated_animation_names_are_refused() -> None:  # CA4
    with pytest.raises(ValidationError, match="repeated: walk"):
        AnimationSet(model="a.bbmodel", animations=(spec(), spec()))  # type: ignore[arg-type]


@given(st.from_regex(r"\A[a-z][a-z0-9_]{0,20}\Z"))
def test_any_name_is_just_a_name(name: str) -> None:  # CA5
    assert spec(name=name).full_poses() == spec().full_poses()


def test_every_field_of_the_schema_is_described() -> None:  # CA6
    schema = AnimationSet.model_json_schema()
    objects = [schema, *schema["$defs"].values()]
    for item in objects:
        for name, field in item.get("properties", {}).items():
            assert field.get("description"), name
    rotation = schema["$defs"]["BonePose"]["properties"]["rotation"]["description"]
    for word in ("FORWARD", "BACKWARD", "LEFT", "RIGHT"):
        assert word in rotation


@given(poses)
def test_json_round_trip(pose: Pose) -> None:
    assert Pose.model_validate_json(pose.model_dump_json()) == pose


def test_one_number_scales_every_axis() -> None:
    bone = spec(poses=[{"time": 0, "bones": {"head": {"scale": 2}}}]).poses[0].bones["head"]
    assert bone.value("scale") == (2, 2, 2)

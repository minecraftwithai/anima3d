"""Writing animations into a project (SPEC-006)."""

import copy
from typing import Any

import numpy as np
import pytest

from anima3d.core.bbmodel.link import link_bones
from anima3d.core.bbmodel.read import parse_bbmodel
from anima3d.core.bbmodel.write import write_animations
from anima3d.core.motion.motion import Motion
from anima3d.core.motion.tracks import Keyframe, Track, sample
from anima3d.domain.animation import AnimationSpec, BoneGroup
from anima3d.domain.model import Model
from helpers.models import UPPER, humanoid, saved_by_blockbench
from helpers.motions import WALK, spec

WHOLE = {"whole": BoneGroup(origin=(0, 0, 0), children=("body", "right_leg", "left_leg"))}
FROM_BB = {"catmullrom": "smooth", "linear": "linear", "step": "step"}
SOURCES = {"texture-gen": humanoid, "blockbench": lambda: saved_by_blockbench(humanoid())}


def write(source: dict[str, Any], *animations: AnimationSpec) -> tuple[dict[str, Any], Model]:
    model = link_bones(parse_bbmodel(source)[0], UPPER, WHOLE)
    return write_animations(source, model, [Motion(model, item) for item in animations]), model


def read_tracks(data: dict[str, Any], name: str) -> dict[tuple[str, str], Track]:
    """The tracks as Blockbench would read them."""
    (animation,) = [item for item in data["animations"] if item["name"] == name]
    out: dict[tuple[str, str], list[Keyframe]] = {}
    for animator in animation["animators"].values():
        for key in animator["keyframes"]:
            point = key["data_points"][0]
            out.setdefault((animator["name"], key["channel"]), []).append(
                Keyframe(
                    time=key["time"],
                    value=(float(point["x"]), float(point["y"]), float(point["z"])),
                    ease=FROM_BB[key["interpolation"]],  # type: ignore[arg-type]
                )
            )
    return {
        (bone, channel): Track(bone=bone, channel=channel, keyframes=tuple(keys))  # type: ignore[arg-type]
        for (bone, channel), keys in out.items()
    }


@pytest.mark.parametrize("kind", SOURCES)
def test_reading_back_gives_the_linked_model(kind: str) -> None:  # CA1
    data, model = write(SOURCES[kind](), AnimationSpec.model_validate(WALK))
    again, _ = parse_bbmodel(data)
    assert {b.name: b for b in again.bones} == {b.name: b for b in model.bones}
    assert again.animations == ("walk",)
    # A second pass over the result changes nothing in the hierarchy.
    twice, _ = write(data, AnimationSpec.model_validate(WALK))
    assert twice == data


def test_whole_group_is_a_real_group_of_blockbench() -> None:
    data, _ = write(saved_by_blockbench(humanoid()), AnimationSpec.model_validate(WALK))
    (node,) = data["outliner"]
    assert [group["name"] for group in data["groups"]].count("whole") == 1
    assert len(node["children"]) == 3
    assert set(node) == {"uuid", "isOpen", "children"}


def test_tracks_are_written_with_their_values() -> None:  # CA2
    data, model = write(humanoid(), AnimationSpec.model_validate(WALK))
    found = read_tracks(data, "walk")
    leg = found["right_leg", "rotation"]
    assert [(k.time, k.value[0], k.ease) for k in leg.keyframes] == [
        (0, 35, "smooth"),
        (0.5, -35, "smooth"),
        (1, 35, "smooth"),
    ]
    keys = set(data["animations"][0]["animators"])
    assert keys == {
        model.bone(n).uuid for n in ("right_leg", "left_leg", "right_arm", "left_arm")
    } | {model.bone("body").uuid}


def test_mixed_eases_move_the_same_when_read_back() -> None:  # CA2
    poses = [
        {"time": 0, "bones": {"whole": {"position": [0, 0, 0], "scale": 1}}, "ease": "ease_out"},
        {"time": 0.3, "bones": {"whole": {"position": [0, 12, 0], "scale": 1.5}}, "ease": "step"},
        {"time": 0.6, "bones": {"whole": {"position": [3, 12, 0]}}, "ease": "ease_in"},
    ]
    mixed = spec(poses)
    data, model = write(humanoid(), mixed)
    motion = Motion(model, mixed)
    found = read_tracks(data, "a")
    for track in motion.tracks:
        written = found[track.bone, track.channel]
        assert {k.ease for k in written.keyframes} <= {"linear", "step"}
        for time in np.linspace(0, 0.999, 90):
            assert sample(written, time, loop=True) == pytest.approx(
                sample(track, time, loop=True), abs=0.12
            )


def test_other_animations_and_unknown_fields_stay() -> None:  # CA3
    source = humanoid()
    idle = {"uuid": "1", "name": "idle", "loop": "loop", "length": 2, "mystery": [1]}
    source |= {"animations": [idle, {"name": "walk", "length": 9}], "history": {"x": 1}}
    data, _ = write(source, AnimationSpec.model_validate(WALK))
    assert [item["name"] for item in data["animations"]] == ["idle", "walk"]
    assert data["animations"][0] == idle
    assert data["animations"][1]["length"] == 1
    assert data["history"] == {"x": 1}
    assert data["elements"] == source["elements"]


def test_source_is_not_changed() -> None:  # CA5
    source = saved_by_blockbench(humanoid())
    before = copy.deepcopy(source)
    write(source, AnimationSpec.model_validate(WALK))
    assert source == before


def test_loose_boxes_go_into_a_group() -> None:
    source = humanoid()
    head = next(node for node in source["outliner"] if node["name"] == "head")
    source["outliner"].remove(head)
    source["outliner"].append(head["children"][0])
    model, _ = parse_bbmodel(source)
    data = write_animations(source, model, [])
    assert all(isinstance(node, dict) for node in data["outliner"])
    assert parse_bbmodel(data)[0].bone("loose").cubes == model.bone("loose").cubes


def test_uuids_are_unique() -> None:
    nod = spec([{"time": 0, "bones": {"head": {"rotation": [5, 0, 0]}}}])
    data, _ = write(humanoid(), AnimationSpec.model_validate(WALK), nod)
    keys = [
        key["uuid"]
        for animation in data["animations"]
        for animator in animation["animators"].values()
        for key in animator["keyframes"]
    ]
    assert len(keys) == len(set(keys))

"""Reading projects and linking parts (SPEC-002)."""

import copy
from typing import Any

import numpy as np
import pytest

from anima3d.core.bbmodel.link import describe, link_bones
from anima3d.core.bbmodel.read import parse_bbmodel
from anima3d.core.geometry import apply, around, bone_corners, rest_matrices
from anima3d.domain.animation import BoneGroup
from anima3d.domain.model import CubeFace, Model
from anima3d.errors import ModelError, SpecError
from helpers.models import ALL_PARTS, UPPER, humanoid, part, project, saved_by_blockbench


def corners(model: Model) -> dict[str, np.ndarray]:
    rest = rest_matrices(model)
    return {b.name: apply(rest[b.name], bone_corners(b)) for b in model.bones if b.cubes}


def same_places(first: Model, second: Model) -> bool:
    a, b = corners(first), corners(second)
    return a.keys() == b.keys() and all(np.allclose(a[k], b[k]) for k in a)


def test_reads_parts_pivots_and_texture() -> None:  # CA1
    model, image = parse_bbmodel(humanoid())
    assert set(model.names) == set(ALL_PARTS)
    assert model.bone("right_arm").origin == (5, 22, 0)
    assert model.bone("head").cubes[0].end == (4, 32, 4)
    assert image.shape == (64, 64, 4)


def test_blockbench_layout_gives_the_same_model() -> None:  # CA2
    assert parse_bbmodel(saved_by_blockbench(humanoid()))[0] == parse_bbmodel(humanoid())[0]


def test_nested_parts_keep_their_parent() -> None:
    data = humanoid()
    nodes = {node["name"]: node for node in data["outliner"]}
    nodes["body"]["children"].append(nodes["head"])
    data["outliner"].remove(nodes["head"])
    model, _ = parse_bbmodel(data)
    assert model.bone("head").parent == "body"
    assert model.names.index("body") < model.names.index("head")


def test_linking_moves_nothing_at_rest() -> None:  # CA3
    model, _ = parse_bbmodel(humanoid())
    linked = link_bones(model, UPPER)
    assert linked.bone("head").parent == "body"
    assert same_places(model, linked)


def test_whole_body_group_turns_everything() -> None:  # CA7
    model, _ = parse_bbmodel(humanoid())
    whole = BoneGroup(origin=(0, 0, 0), children=("body", "right_leg", "left_leg"))
    linked = link_bones(model, UPPER, {"whole": whole})
    assert same_places(model, linked)
    assert linked.ancestors("head") == ("body", "whole")
    turned = linked.model_copy(
        update={
            "bones": tuple(
                b.model_copy(update={"rotation": (0.0, 0.0, 90.0)}) if b.name == "whole" else b
                for b in linked.bones
            )
        }
    )
    turn = around((0, 0, 0), (0, 0, 90))
    before, after = corners(model), corners(turned)
    assert all(np.allclose(apply(turn, before[name]), after[name]) for name in before)


def test_groups_can_carry_groups() -> None:
    model, _ = parse_bbmodel(humanoid())
    groups = {
        "whole": BoneGroup(origin=(0, 0, 0), children=("torso", "right_leg", "left_leg")),
        "torso": BoneGroup(origin=(0, 12, 0), children=("body", "head", "right_arm", "left_arm")),
    }
    linked = link_bones(model, {}, groups)
    assert linked.ancestors("head") == ("torso", "whole")
    assert same_places(model, linked)
    # A project that already has the groups (saved by anima3d) accepts the same request.
    assert link_bones(linked, {}, groups) == linked


@pytest.mark.parametrize(
    ("parents", "groups", "words"),
    [
        ({"hat": "head"}, {}, "no part 'hat'"),
        ({"head": "hat"}, {}, "no part 'hat'"),
        ({"head": "body", "body": "head"}, {}, "in a circle"),
        ({"head": "head"}, {}, "in a circle"),
        ({}, {"g": ("nope",)}, "no part 'nope'"),
        ({}, {"head": ("body",)}, "already has a part"),
        ({"head": "body"}, {"g": ("head", "left_leg")}, "share one parent"),
        ({}, {"a": ("b",), "b": ("a",)}, "contain each other"),
        ({}, {"a": ("a",)}, "contains itself|no part"),
    ],
)
def test_bad_links_are_explained(  # CA4
    parents: dict[str, str], groups: dict[str, tuple[str, ...]], words: str
) -> None:
    model, _ = parse_bbmodel(humanoid())
    made = {name: BoneGroup(origin=(0, 0, 0), children=kids) for name, kids in groups.items()}
    with pytest.raises(SpecError, match=words):
        link_bones(model, parents, made)


def test_rotated_parent_suggests_a_group() -> None:  # CA4
    cow = project(
        part("body", [0, 12, 0], ([-4, 8, -4], [8, 8, 8]), rotation=[90, 0, 0]),
        part("head", [0, 14, -8], ([-3, 12, -12], [6, 6, 4])),
    )
    model, _ = parse_bbmodel(cow)
    with pytest.raises(SpecError, match="create a group"):
        link_bones(model, {"head": "body"})
    group = {"torso": BoneGroup(origin=(0, 12, 0), children=("body", "head"))}
    assert same_places(model, link_bones(model, {}, group))


def test_box_uv_equals_the_same_faces_written_one_by_one() -> None:  # CA5
    for mirror in (False, True):
        boxed = project(part("box", [0, 0, 0], ([0, 0, 0], [4, 6, 2]), uv=[3, 5], mirror=mirror))
        faces = parse_bbmodel(boxed)[0].bone("box").cubes[0].faces
        by_face = copy.deepcopy(boxed)
        element = by_face["elements"][0]
        element["box_uv"] = False
        element["faces"] = {f.value: {"uv": list(v.uv), "texture": 0} for f, v in faces.items()}
        assert parse_bbmodel(by_face)[0] == parse_bbmodel(boxed)[0]
    assert faces[CubeFace.NORTH].uv == (9, 7, 5, 13)  # mirrored: read right to left


def test_uv_scale_follows_the_real_texture_size() -> None:
    data = project(part("box", [0, 0, 0], ([0, 0, 0], [4, 4, 4])), size=(64, 64))
    data["textures"][0]["uv_width"] = data["textures"][0]["uv_height"] = 32
    uv = parse_bbmodel(data)[0].bone("box").cubes[0].faces[CubeFace.NORTH].uv
    assert uv == (8, 8, 16, 16)


def _without(key: str) -> dict[str, Any]:
    data = humanoid()
    del data[key]
    return data


@pytest.mark.parametrize(
    ("data", "words"),
    [
        ({**humanoid(), "meta": {"format_version": "4.10"}}, "old format 4.10"),
        (_without("meta"), "not a Blockbench project"),
        (_without("textures"), "no texture"),
        ({**humanoid(), "textures": [{"path": "/x.png"}]}, "not inside the project"),
        ({**humanoid(), "textures": [{"source": "data:image/png;base64,AAAA"}]}, "cannot be read"),
        ({**humanoid(), "elements": []}, "no visible boxes"),
        (project(*[part("a", [0, 0, 0], ([0, 0, 0], [1, 1, 1]))] * 2), "unique"),
    ],
)
def test_unusable_projects_say_what_to_do(data: dict[str, Any], words: str) -> None:  # CA6
    with pytest.raises(ModelError, match=words):
        parse_bbmodel(data)


def test_loose_boxes_and_other_elements_are_reported() -> None:
    data = humanoid()
    head = next(node for node in data["outliner"] if node["name"] == "head")
    data["outliner"].remove(head)
    data["outliner"].append(head["children"][0])
    data["elements"].append({"type": "locator", "uuid": "x", "name": "hand"})
    model, _ = parse_bbmodel(data)
    assert len(model.bone("loose").cubes) == 1
    assert any("locator" in text for text in model.warnings)
    assert any("'loose'" in text for text in model.warnings)


def test_describe_lists_sizes_and_contacts() -> None:
    info = describe(parse_bbmodel(humanoid())[0])
    parts = {bone.name: bone for bone in info.bones}
    assert parts["head"].low == (-4, 24, -4)
    assert set(parts["body"].touches) == {"head", *UPPER, "right_leg", "left_leg"} - {"body"}
    assert "head" not in parts["right_arm"].touches  # only an edge in common

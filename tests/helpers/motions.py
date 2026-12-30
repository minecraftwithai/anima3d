"""Animations of the dummy mob."""

from collections.abc import Mapping
from typing import Any

from anima3d.core.bbmodel.link import link_bones
from anima3d.core.bbmodel.read import parse_bbmodel
from anima3d.core.motion.motion import Motion
from anima3d.domain.animation import AnimationSpec, BoneGroup
from helpers.models import UPPER, humanoid

WALK: dict[str, Any] = {
    "name": "walk",
    "length": 1,
    "mirror_half": True,
    "poses": [
        {
            "time": 0,
            "label": "contact",
            "bones": {
                "right_leg": {"rotation": [35, 0, 0]},
                "left_leg": {"rotation": [-35, 0, 0]},
                "right_arm": {"rotation": [-30, 0, 0]},
                "left_arm": {"rotation": [30, 0, 0]},
                "body": {"position": [0, 0, 0]},
            },
        },
        {"time": 0.25, "label": "passing", "bones": {"body": {"position": [0, 1, 0]}}},
    ],
}


def spec(poses: list[dict[str, Any]], **changes: Any) -> AnimationSpec:
    return AnimationSpec.model_validate({"name": "a", "length": 1, "poses": poses} | changes)


def motion(
    animation: AnimationSpec,
    data: dict[str, Any] | None = None,
    parents: Mapping[str, str] = UPPER,
    groups: Mapping[str, BoneGroup] | None = None,
) -> Motion:
    model, _ = parse_bbmodel(data or humanoid())
    return Motion(link_bones(model, parents, groups), animation)


def walk() -> Motion:
    return motion(AnimationSpec.model_validate(WALK))

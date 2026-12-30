"""The animation spec: free poses over time, written by the AI (SPEC-001).

Rotations are degrees added to the part at rest. Signs, for a mob that looks towards ``-z``:
``x`` positive swings a hanging part (arm, leg) forward and tilts an upright part (head, body)
backward; ``y`` positive turns to the mob's left; ``z`` positive swings a hanging part to the
mob's right and tilts an upright part to its left.
"""

import re
from pathlib import Path
from typing import Annotated, Literal, Self

from pydantic import AfterValidator, Field, model_validator

from anima3d.domain.base import ONE, DomainModel, Vec3

SNAKE_CASE = r"^[a-z][a-z0-9_]*$"
MAX_LENGTH = 30.0
"""Longest animation, in seconds."""
MAX_NAME = 64

Interpolation = Literal["smooth", "linear", "step"]
Ease = Literal["smooth", "linear", "step", "ease_in", "ease_out"]
LoopMode = Literal["loop", "once", "hold"]
Channel = Literal["rotation", "position", "scale"]
CHANNELS: tuple[Channel, ...] = ("rotation", "position", "scale")

_SIDE = re.compile(r"(?<![A-Za-z])(left|right)(?![a-z])|(Left|Right)(?![a-z])")
_OTHER_SIDE = {"left": "right", "right": "left", "Left": "Right", "Right": "Left"}


def _millis(value: float) -> float:
    return round(value, 3)


def _positive_scale(value: Vec3 | float | None) -> Vec3 | float | None:
    if value is not None and min(value if isinstance(value, tuple) else (value,)) <= 0:
        msg = "scale must be greater than 0 (1 is the normal size; use 0.01 to hide a part)"
        raise ValueError(msg)
    return value


Seconds = Annotated[float, AfterValidator(_millis)]


class BonePose(DomainModel):
    """What one part (or group) does in a pose; leave out what this pose does not decide."""

    rotation: Vec3 | None = Field(
        default=None,
        description=(
            "Degrees [x, y, z] added to the rest rotation. x+: a hanging part (arm, leg) swings "
            "FORWARD, an upright part (head, body) tilts BACKWARD (looks up). y+: turns to the "
            "mob's LEFT. z+: a hanging part swings to the mob's RIGHT, an upright part tilts to "
            "its LEFT."
        ),
    )
    position: Vec3 | None = Field(
        default=None,
        description=(
            "Pixels [x, y, z] added to the rest position (16 = 1 block). x+: the mob's right, "
            "y+: up, z+: backward (the mob looks to -z)."
        ),
    )
    scale: Annotated[Vec3 | float | None, AfterValidator(_positive_scale)] = Field(
        default=None,
        description="Size, 1 = normal: one number for all axes or [x, y, z]. Always above 0.",
    )

    def value(self, channel: Channel) -> Vec3 | None:
        """The three numbers of ``channel``, or ``None`` when this pose does not set it."""
        found = getattr(self, channel)
        if isinstance(found, float):
            return (found, found, found)
        return None if found is None else tuple(found)


class Pose(DomainModel):
    """The parts that matter at one instant."""

    time: Seconds = Field(ge=0, description="Instant in seconds, from 0 to the length.")
    bones: dict[str, BonePose] = Field(
        description="Part or group name -> what it does. Only the parts this pose decides."
    )
    ease: Ease | None = Field(
        default=None,
        description=(
            "How the movement LEAVES this pose until the next one: 'smooth' (curve through the "
            "poses), 'linear', 'step' (stay still, then jump), 'ease_in' (start slow, speed up: "
            "a fall, a strike), 'ease_out' (start fast, slow down: a landing). Null: the part's "
            "'overrides' or the animation's 'interpolation'."
        ),
    )
    label: str | None = Field(
        default=None, max_length=40, description="Short name shown in the preview: 'contact'."
    )


class AnimationSpec(DomainModel):
    """One animation, any movement: a name, a length and its poses."""

    name: str = Field(
        pattern=SNAKE_CASE,
        max_length=MAX_NAME,
        description="Any snake_case name: 'walk', 'sneeze_and_sit'. No name is special.",
    )
    length: Seconds = Field(gt=0, le=MAX_LENGTH, description="Duration in seconds (up to 30).")
    loop: LoopMode = Field(
        default="loop",
        description=(
            "'loop': repeats (its end is joined to its start for you), 'once': plays and goes "
            "back to rest, 'hold': plays and stays in the last pose."
        ),
    )
    interpolation: Interpolation = Field(
        default="smooth", description="Default way to go from one pose to the next."
    )
    overrides: dict[str, Ease] = Field(
        default={}, description="Part name -> its own default way, e.g. {'jaw': 'linear'}."
    )
    mirror_half: bool = Field(
        default=False,
        description=(
            "Write only the first half (times below length / 2) and get the second half with "
            "left and right swapped, as in a walk. Needs loop='loop'."
        ),
    )
    poses: tuple[Pose, ...] = Field(min_length=1, description="The poses, in any order.")

    @model_validator(mode="after")
    def _check_times(self) -> Self:
        times = [pose.time for pose in self.poses]
        late = [t for t in times if t > self.length]
        if late:
            msg = f"poses at {late} are after the end: use times up to 'length' ({self.length})"
            raise ValueError(msg)
        repeated = sorted({t for t in times if times.count(t) > 1})
        if repeated:
            msg = f"more than one pose at {repeated} s: join their 'bones' in a single pose"
            raise ValueError(msg)
        if self.mirror_half:
            if self.loop != "loop":
                msg = "mirror_half needs loop='loop': write every pose, or change 'loop'"
                raise ValueError(msg)
            second = [t for t in times if t >= self.length / 2]
            if second:
                msg = (
                    f"mirror_half writes the second half for you: poses at {second} must be "
                    f"below {self.length / 2} s (length / 2), or turn mirror_half off"
                )
                raise ValueError(msg)
        return self

    def full_poses(self) -> tuple[Pose, ...]:
        """The poses in time order, with the mirrored half when ``mirror_half`` is set."""
        poses = sorted(self.poses, key=lambda pose: pose.time)
        if self.mirror_half:
            half = self.length / 2
            poses += [
                mirror_pose(pose).model_copy(update={"time": _millis(pose.time + half)})
                for pose in poses
            ]
        return tuple(poses)


class BoneGroup(DomainModel):
    """A new pivot that carries parts along, for movements the model did not foresee."""

    origin: Vec3 = Field(
        description="Pivot [x, y, z] in the model's space, anywhere; [0, 0, 0] is the ground "
        "under the mob."
    )
    children: tuple[str, ...] = Field(
        min_length=1, description="Parts (or other groups) it carries; they share one parent."
    )


class AnimationSet(DomainModel):
    """What to animate: a model, how its parts are linked, and the animations."""

    model: Path = Field(description="Path of the .bbmodel to animate (it is never changed).")
    name: str | None = Field(
        default=None,
        pattern=SNAKE_CASE,
        max_length=MAX_NAME,
        description="Name of the result. Null: taken from the model's file name.",
    )
    parents: dict[str, str] = Field(
        default={},
        description="Child part -> parent part it follows: {'head': 'body', 'left_arm': 'body'}.",
    )
    groups: dict[str, BoneGroup] = Field(
        default={},
        description="New pivots by name. The whole mob: {'whole': {'origin': [0, 0, 0], "
        "'children': [every part without a parent]}}. Animate them like parts.",
    )
    animations: tuple[AnimationSpec, ...] = Field(
        min_length=1, description="The animations to make or replace (others are kept)."
    )

    @model_validator(mode="after")
    def _unique_names(self) -> Self:
        names = [animation.name for animation in self.animations]
        repeated = sorted({name for name in names if names.count(name) > 1})
        if repeated:
            msg = f"animation names must be unique, repeated: {', '.join(repeated)}"
            raise ValueError(msg)
        return self


def mirror_name(name: str) -> str:
    """The part on the other side: ``left_arm`` -> ``right_arm``; others stay as they are."""
    return _SIDE.sub(lambda found: _OTHER_SIDE[found.group()], name)


def mirror_pose(pose: Pose) -> Pose:
    """The same pose seen in a mirror: sides swapped, turned the other way."""

    def flip(value: Vec3 | None, signs: Vec3) -> Vec3 | None:
        if value is None:
            return None
        x, y, z = (v * s + 0.0 for v, s in zip(value, signs, strict=True))
        return (x, y, z)

    bones = {
        mirror_name(name): bone.model_copy(
            update={
                "rotation": flip(bone.rotation, (1.0, -1.0, -1.0)),
                "position": flip(bone.position, (-1.0, 1.0, 1.0)),
            }
        )
        for name, bone in pose.bones.items()
    }
    return pose.model_copy(update={"bones": bones})


def rest_value(channel: Channel) -> Vec3:
    """What ``channel`` is worth when a part is at rest."""
    return ONE if channel == "scale" else (0.0, 0.0, 0.0)

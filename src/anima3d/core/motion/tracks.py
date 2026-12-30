"""Turn poses into tracks and read them at any instant (SPEC-003).

The curves follow Blockbench's rules, so the preview moves like the model does there.
"""

import itertools
import math
from bisect import bisect_right
from collections.abc import Mapping, Sequence

from anima3d.core.geometry import around, rest_matrices
from anima3d.domain.animation import (
    CHANNELS,
    AnimationSpec,
    Channel,
    Ease,
    Pose,
    rest_value,
)
from anima3d.domain.base import ONE, ZERO, DomainModel, Matrix, Vec3
from anima3d.domain.model import Model
from anima3d.errors import SpecError

BAKE_LIMITS: dict[Channel, float] = {"rotation": 0.5, "position": 0.1, "scale": 0.01}
"""Largest difference between a baked track and the original."""
_PURE = ("smooth", "linear", "step")
_SAFETY = 0.7
_PROBES = 8
_SHORTEST = 0.002
_SMOOTH_WRAP = 3
"""Keyframes a looping track needs for its curve to go around the seam."""


class Keyframe(DomainModel):
    """A value at an instant, and how the movement leaves it."""

    time: float
    value: Vec3
    ease: Ease = "smooth"


class Track(DomainModel):
    """One channel of one part over time; keyframes in order."""

    bone: str
    channel: Channel
    keyframes: tuple[Keyframe, ...]


def build_tracks(spec: AnimationSpec, model: Model) -> tuple[Track, ...]:
    """The tracks of an animation.

    A part that has no value at 0 starts at rest there. In a loop, every track without a value at
    the end gets a copy of its start, so the movement closes.

    Raises:
        SpecError: A pose or override names a part the model does not have.
    """
    poses = spec.full_poses()
    _check_names(spec, poses, model)
    tracks = []
    for bone in model.names:
        default: Ease = spec.overrides.get(bone, spec.interpolation)
        for channel in CHANNELS:
            keys = [
                Keyframe(time=pose.time, value=value, ease=pose.ease or default)
                for pose in poses
                if bone in pose.bones and (value := pose.bones[bone].value(channel)) is not None
            ]
            if not keys:
                continue
            if keys[0].time > 0:
                ease = (poses[0].ease if poses[0].time == 0 else None) or default
                keys.insert(0, Keyframe(time=0.0, value=rest_value(channel), ease=ease))
            if spec.loop == "loop" and keys[-1].time < spec.length:
                keys.append(keys[0].model_copy(update={"time": spec.length}))
            tracks.append(Track(bone=bone, channel=channel, keyframes=tuple(keys)))
    return tuple(tracks)


def _check_names(spec: AnimationSpec, poses: Sequence[Pose], model: Model) -> None:
    known = set(model.names)
    for pose in poses:
        unknown = sorted(pose.bones.keys() - known)
        if unknown:
            hint = " (mirror_half also uses the part of the other side)" if spec.mirror_half else ""
            msg = (
                f"animation {spec.name!r}, pose at {pose.time} s: the model has no part "
                f"{', '.join(map(repr, unknown))}{hint}; use one of {', '.join(model.names)}"
            )
            raise SpecError(msg)
    unknown = sorted(spec.overrides.keys() - known)
    if unknown:
        msg = (
            f"animation {spec.name!r}, overrides: the model has no part "
            f"{', '.join(map(repr, unknown))}; use one of {', '.join(model.names)}"
        )
        raise SpecError(msg)


def _curve(p0: float, p1: float, p2: float, p3: float, t: float) -> float:
    """Uniform Catmull-Rom from ``p1`` to ``p2``."""
    v0, v1 = (p2 - p0) / 2, (p3 - p1) / 2
    return (
        (2 * p1 - 2 * p2 + v0 + v1) * t**3 + (-3 * p1 + 3 * p2 - 2 * v0 - v1) * t**2 + v0 * t + p1
    )


def sample(track: Track, time: float, *, loop: bool) -> Vec3:
    """The value of a track at ``time``; a loop goes around, the others stay at the ends."""
    keys = track.keyframes
    if loop and keys[-1].time > 0:
        time = math.fmod(time, keys[-1].time)
    index = bisect_right(keys, time, key=lambda key: key.time) - 1
    if index < 0:
        return keys[0].value
    start = keys[index]
    if index == len(keys) - 1 or start.time == time or start.ease == "step":
        return start.value
    end = keys[index + 1]
    t = (time - start.time) / (end.time - start.time)
    if start.ease == "smooth":
        before, after = keys[max(index - 1, 0)], keys[min(index + 2, len(keys) - 1)]
        if loop and len(keys) >= _SMOOTH_WRAP:
            before = keys[-2] if index == 0 else before
            after = keys[1] if index == len(keys) - 2 else after
        x, y, z = (
            _curve(*values, t)
            for values in zip(before.value, start.value, end.value, after.value, strict=True)
        )
        return (x, y, z)
    if start.ease == "ease_in":
        t = t * t
    elif start.ease == "ease_out":
        t = 1 - (1 - t) ** 2
    x, y, z = (a + (b - a) * t for a, b in zip(start.value, end.value, strict=True))
    return (x, y, z)


def bake(track: Track, *, loop: bool) -> Track:
    """The same movement with a single way to interpolate, as other programs read it.

    A track that is all smooth, all linear or all step stays as it is. Any other becomes linear
    keyframes (step stretches stay step), close to the original within ``BAKE_LIMITS``.
    """
    keys = track.keyframes
    eases = {key.ease for key in keys[:-1]}
    if len(eases) <= 1 and not eases - set(_PURE):
        only = next(iter(eases), "linear")
        last = keys[-1].model_copy(update={"ease": only})
        return track.model_copy(update={"keyframes": (*keys[:-1], last)})
    out: list[Keyframe] = []
    for index, (start, end) in enumerate(itertools.pairwise(keys)):
        kept: Ease = "step" if start.ease == "step" else "linear"
        out.append(start.model_copy(update={"ease": kept}))
        if start.ease in ("smooth", "ease_in", "ease_out"):
            # The last instant of a loop reads as its start: use the stored end value instead.
            times = _split(track, start, end, loop=loop, last=index == len(keys) - 2)
            out += [
                Keyframe(time=time, value=sample(track, time, loop=loop), ease="linear")
                for time in times
            ]
    out.append(keys[-1].model_copy(update={"ease": "linear"}))
    return track.model_copy(update={"keyframes": tuple(out)})


def _split(track: Track, start: Keyframe, end: Keyframe, *, loop: bool, last: bool) -> list[float]:
    """Instants to add between two keyframes so that straight lines follow the curve."""
    limit = BAKE_LIMITS[track.channel] * _SAFETY

    def value(time: float) -> Vec3:
        return end.value if last and time == end.time else sample(track, time, loop=loop)

    def divide(a: float, b: float) -> list[float]:
        first, final = value(a), value(b)
        worst = 0.0
        for step in range(1, _PROBES):
            t = step / _PROBES
            real = value(a + (b - a) * t)
            worst = max(
                worst,
                *(abs(p + (q - p) * t - r) for p, q, r in zip(first, final, real, strict=True)),
            )
        if worst <= limit or b - a <= _SHORTEST:
            return []
        middle = round((a + b) / 2, 5)
        return [*divide(a, middle), middle, *divide(middle, b)]

    return divide(start.time, end.time)


def pose_at(tracks: Sequence[Track], model: Model, time: float, *, loop: bool) -> dict[str, Matrix]:
    """Where every part is at ``time``: the transform of its boxes, in the model's space."""
    values: dict[str, dict[Channel, Vec3]] = {}
    for track in tracks:
        values.setdefault(track.bone, {})[track.channel] = sample(track, time, loop=loop)
    return _matrices(model, values)


def pose_matrices(model: Model, pose: Pose) -> dict[str, Matrix]:
    """Where every part is in a single pose; what it does not set stays at rest.

    Raises:
        SpecError: The pose names a part the model does not have.
    """
    unknown = sorted(pose.bones.keys() - set(model.names))
    if unknown:
        msg = (
            f"the model has no part {', '.join(map(repr, unknown))}; "
            f"use one of {', '.join(model.names)}"
        )
        raise SpecError(msg)
    values = {
        name: {channel: value for channel in CHANNELS if (value := bone.value(channel))}
        for name, bone in pose.bones.items()
    }
    return _matrices(model, values)


def _matrices(model: Model, values: Mapping[str, Mapping[Channel, Vec3]]) -> dict[str, Matrix]:
    if not values:
        return rest_matrices(model)
    out: dict[str, Matrix] = {}
    for bone in model.bones:
        own = values.get(bone.name, {})
        turn = own.get("rotation", ZERO)
        rotation = (
            bone.rotation[0] + turn[0],
            bone.rotation[1] + turn[1],
            bone.rotation[2] + turn[2],
        )
        matrix = around(bone.origin, rotation, own.get("position", ZERO), own.get("scale", ONE))
        out[bone.name] = matrix if bone.parent is None else out[bone.parent] @ matrix
    return out

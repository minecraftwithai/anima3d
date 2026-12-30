"""The movement rules (SPEC-005). They inform; none of them stops an animation."""

import itertools
import math
from collections.abc import Iterable

import numpy as np

from anima3d.core.geometry import bounds, contacts, covers
from anima3d.core.motion.motion import Motion
from anima3d.core.motion.tracks import Track, sample
from anima3d.core.validation.measures import Measures
from anima3d.core.validation.registry import RULES, rule
from anima3d.domain.animation import Channel
from anima3d.domain.report import Issue, Report, Severity

GROUND_LIMIT = 0.5
APART_LIMIT = 1.0
STILL_LIMIT = 1.0
SPIN_LIMIT = 180.0
FULL_TURN = 360.0
SEAM_LIMITS: dict[Channel, float] = {"rotation": 0.5, "position": 0.1, "scale": 0.01}
HITCH_SPEED: dict[Channel, float] = {"rotation": 60.0, "position": 10.0, "scale": 1.0}
"""Change of speed at the seam, per second, that is worth telling."""
_HITCH_RATIO = 1.5
_STEP = 0.02
_UNITS: dict[Channel, str] = {"rotation": "°", "position": " px", "scale": "x"}


def check(motion: Motion) -> Report:
    """Measure an animation with every registered rule."""
    measures = Measures(motion)
    issues = [issue for run in RULES.values() for issue in run(measures)]
    order = {Severity.WARNING: 0, Severity.INFO: 1}
    issues.sort(key=lambda issue: (order[issue.severity], issue.code, issue.bone or ""))
    lowest = min(float(heights.min()) for heights in measures.lowest.values())
    turned = {}
    for track in motion.tracks:
        if track.channel == "rotation":
            values = np.array([sample(track, t, loop=False) for t in measures.times])
            x, y, z = (round(float(v), 1) for v in np.ptp(values, axis=0))
            turned[track.bone] = (x, y, z)
    return Report(issues=tuple(issues), lowest_point=round(lowest, 2) + 0.0, rotation_range=turned)


@rule("BELOW_GROUND")
def below_ground(measures: Measures) -> Iterable[Issue]:
    """A part goes under the ground (more than it already does at rest)."""
    for bone, heights in measures.lowest.items():
        floor = min(0.0, float(measures.rest_corners[bone][:, 1].min()))
        worst = int(np.argmin(heights))
        depth = floor - float(heights[worst])
        if depth > GROUND_LIMIT:
            time = measures.times[worst]
            yield Issue(
                code="BELOW_GROUND",
                severity=Severity.WARNING,
                message=(
                    f"{bone!r} goes {depth:.1f} px under the ground at {time:.2f} s: raise the "
                    "body (position y) or bend less, unless this is wanted"
                ),
                bone=bone,
                time=round(time, 3),
            )


@rule("FLOATING")
def floating(measures: Measures) -> Iterable[Issue]:
    """The mob never touches the ground, although it stands on it at rest."""
    rest = min(float(points[:, 1].min()) for points in measures.rest_corners.values())
    heights = np.min(np.stack(list(measures.lowest.values())), axis=0)
    closest = int(np.argmin(heights))
    if abs(rest) <= GROUND_LIMIT and heights[closest] > GROUND_LIMIT:
        yield Issue(
            code="FLOATING",
            severity=Severity.INFO,
            message=(
                f"nothing touches the ground during the whole animation (closest: "
                f"{heights[closest]:.1f} px): lower the body (position y) if it should stand"
            ),
            time=round(measures.times[closest], 3),
        )


def _seam(track: Track) -> float:
    """How far the end of a track is from its start (a full turn is no distance)."""
    apart = []
    for a, b in zip(track.keyframes[0].value, track.keyframes[-1].value, strict=True):
        distance = abs(a - b)
        if track.channel == "rotation":
            distance = abs(math.remainder(distance, FULL_TURN))
        apart.append(distance)
    return max(apart)


@rule("LOOP_JUMP")
def loop_jump(measures: Measures) -> Iterable[Issue]:
    """A loop ends in another place than it starts."""
    spec = measures.motion.spec
    if spec.loop != "loop":
        return
    worst: dict[str, tuple[float, Track]] = {}
    for track in measures.motion.tracks:
        distance = _seam(track)
        ratio = distance / SEAM_LIMITS[track.channel]
        if ratio > 1 and ratio > worst.get(track.bone, (0.0, track))[0]:
            worst[track.bone] = (ratio, track)
    for bone, (_, track) in worst.items():
        yield Issue(
            code="LOOP_JUMP",
            severity=Severity.WARNING,
            message=(
                f"{bone!r} jumps {_seam(track):.1f}{_UNITS[track.channel]} ({track.channel}) when "
                f"the loop restarts: make the pose at {spec.length} s equal to the one at 0, or "
                "remove it (the loop is closed for you)"
            ),
            bone=bone,
            time=spec.length,
        )


@rule("LOOP_HITCH")
def loop_hitch(measures: Measures) -> Iterable[Issue]:
    """A loop changes speed suddenly where it restarts, and nowhere else."""
    spec = measures.motion.spec
    if spec.loop != "loop" or spec.length <= 4 * _STEP:
        return
    for track in measures.motion.tracks:
        if _seam(track) > SEAM_LIMITS[track.channel]:
            continue
        count = round(spec.length / _STEP)
        step = spec.length / count
        values = np.array([sample(track, i * step, loop=True) for i in range(count)])
        values = np.vstack([values, track.keyframes[-1].value])
        speeds = np.diff(values, axis=0) / step
        seam = float(np.abs(speeds[0] - speeds[-1]).max())
        inside = float(np.abs(np.diff(speeds, axis=0)).max())
        if seam > HITCH_SPEED[track.channel] and seam > _HITCH_RATIO * inside:
            yield Issue(
                code="LOOP_HITCH",
                severity=Severity.INFO,
                message=(
                    f"{track.bone!r} changes speed suddenly ({track.channel}) when the loop "
                    "restarts: put a pose near the end that already leads to the first one"
                ),
                bone=track.bone,
                time=spec.length,
            )


@rule("DETACHED")
def detached(measures: Measures) -> Iterable[Issue]:
    """A part moves away from the part it belongs to."""
    for bone in measures.motion.model.bones:
        parent = bone.parent
        if parent is None or parent not in measures.corners or bone.name not in measures.corners:
            continue
        distance, time = measures.widest_gap(parent, bone.name)
        extra = distance - measures.rest_gap(parent, bone.name)
        if extra > APART_LIMIT:
            yield Issue(
                code="DETACHED",
                severity=Severity.WARNING,
                message=(
                    f"{bone.name!r} is {extra:.1f} px away from {parent!r} at {time:.2f} s: use "
                    "less position (or scale) on it, unless it should come off"
                ),
                bone=bone.name,
                time=round(time, 3),
            )


@rule("UNLINKED")
def unlinked(measures: Measures) -> Iterable[Issue]:
    """The main part moves and a part that touches it stays behind."""
    model = measures.motion.model
    touching = contacts(model)
    main = max(touching, key=lambda name: len(touching[name]))
    for other in touching[main]:
        if main in model.ancestors(other) or other in model.ancestors(main):
            continue
        distance, time = measures.widest_gap(main, other)
        extra = distance - measures.rest_gap(main, other)
        if extra > APART_LIMIT:
            yield Issue(
                code="UNLINKED",
                severity=Severity.WARNING,
                message=(
                    f"{other!r} touches {main!r} at rest but is {extra:.1f} px away at "
                    f"{time:.2f} s: link it with parents {{{other!r}: {main!r}}}, or move both"
                ),
                bone=other,
                time=round(time, 3),
            )
    yield from _loose_layers(measures)


def _loose_layers(measures: Measures) -> Iterable[Issue]:
    """An outer layer (hat, jacket) that does not follow the part it covers."""
    model = measures.motion.model
    boxes = {name: bounds(points) for name, points in measures.rest_corners.items()}
    for inner, outer in itertools.permutations(boxes, 2):
        if inner in model.ancestors(outer) or not covers(boxes[outer], boxes[inner]):
            continue
        distance, time = measures.drift(inner, outer)
        if distance > APART_LIMIT:
            yield Issue(
                code="UNLINKED",
                severity=Severity.WARNING,
                message=(
                    f"{outer!r} is a layer over {inner!r} but does not follow it ({distance:.1f} "
                    f"px off at {time:.2f} s): link it with parents {{{outer!r}: {inner!r}}}"
                ),
                bone=outer,
                time=round(time, 3),
            )


@rule("BARELY_MOVES")
def barely_moves(measures: Measures) -> Iterable[Issue]:
    """Nothing visible happens."""
    farthest = max(
        float(np.linalg.norm(points - measures.rest_corners[bone], axis=2).max())
        for bone, points in measures.corners.items()
    )
    if farthest < STILL_LIMIT:
        yield Issue(
            code="BARELY_MOVES",
            severity=Severity.INFO,
            message=(
                f"the largest movement is {farthest:.2f} px, hard to see in the game: use larger "
                "values if it should be noticed"
            ),
        )


@rule("FAST_SPIN")
def fast_spin(measures: Measures) -> Iterable[Issue]:
    """A part turns more than half a turn between two poses."""
    for track in measures.motion.tracks:
        if track.channel != "rotation":
            continue
        for start, end in itertools.pairwise(track.keyframes):
            turn = max(abs(b - a) for a, b in zip(start.value, end.value, strict=True))
            if turn > SPIN_LIMIT and start.ease != "step":
                yield Issue(
                    code="FAST_SPIN",
                    severity=Severity.INFO,
                    message=(
                        f"{track.bone!r} turns {turn:.0f}° between {start.time} s and "
                        f"{end.time} s: it goes the long way around; check that it is wanted"
                    ),
                    bone=track.bone,
                    time=start.time,
                )
                break

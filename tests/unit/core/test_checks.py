"""The movement rules (SPEC-005)."""

from typing import Any

import pytest

from anima3d.core.motion.motion import Motion
from anima3d.core.validation import check
from anima3d.core.validation.measures import Measures
from anima3d.core.validation.registry import RULES, rule
from anima3d.domain.animation import BoneGroup
from anima3d.domain.report import Issue, Severity
from helpers.models import UPPER, humanoid, part, project
from helpers.motions import motion, spec, walk

WHOLE = {"whole": BoneGroup(origin=(0, 0, 0), children=("body", "right_leg", "left_leg"))}


def turn(bone: str, *keys: tuple[float, float], channel: str = "rotation", **extra: Any) -> Motion:
    """One part on its x axis (rotation) or height (position)."""
    poses = [
        {"time": t, "bones": {bone: {channel: [v, 0, 0] if channel == "rotation" else [0, v, 0]}}}
        for t, v in keys
    ]
    return motion(spec(poses, **extra), groups=WHOLE)


def codes(item: Motion) -> set[str]:
    return {issue.code for issue in check(item).issues}


CASES = {
    "BELOW_GROUND": (
        turn("whole", (0, 0), (0.5, -2), channel="position"),
        turn("whole", (0, 0), (0.5, 2), channel="position"),
    ),
    "FLOATING": (
        turn("whole", (0, 5), (0.5, 7), channel="position"),
        turn("whole", (0, 0), (0.5, 7), channel="position"),
    ),
    "LOOP_JUMP": (turn("head", (0, 0), (1, 20)), turn("head", (0, 0), (0.5, 20))),
    "LOOP_HITCH": (
        motion(
            spec(
                [
                    {"time": 0, "bones": {"head": {"rotation": [0, 0, 0]}}, "ease": "ease_out"},
                    {"time": 0.5, "bones": {"head": {"rotation": [40, 0, 0]}}, "ease": "ease_in"},
                ]
            )
        ),
        turn("head", (0, 0), (0.25, 20), (0.75, -20)),
    ),
    "DETACHED": (
        turn("right_arm", (0, 0), (0.5, 20), channel="position"),
        turn("right_arm", (0, 0), (0.5, 60)),
    ),
    "UNLINKED": (
        motion(spec([{"time": 0, "bones": {"body": {"rotation": [-40, 0, 0]}}}]), parents={}),
        motion(spec([{"time": 0, "bones": {"body": {"rotation": [0, 5, 0]}}}])),
    ),
    "BARELY_MOVES": (turn("head", (0, 0), (0.5, 1)), turn("head", (0, 0), (0.5, 30))),
    "FAST_SPIN": (turn("head", (0, 0), (0.5, 200)), turn("head", (0, 0), (0.5, 170))),
}


@pytest.mark.parametrize("code", sorted(CASES))
def test_each_rule_fires_only_when_it_should(code: str) -> None:  # CA1
    bad, good = CASES[code]
    assert code in codes(bad)
    assert code not in codes(good)


def test_every_rule_has_a_case() -> None:
    assert set(CASES) == set(RULES)


def test_a_dip_between_poses_is_found() -> None:  # CA2 and CA3
    # The leg is level with the ground at both poses, but stretches below it on the way.
    poses = [
        {"time": 0, "bones": {"right_leg": {"rotation": [-40, 0, 0], "position": [0, -2, 0]}}},
        {"time": 0.4, "bones": {"right_leg": {"rotation": [40, 0, 0], "position": [0, -2, 0]}}},
    ]
    item = motion(spec(poses, loop="hold", interpolation="linear", length=0.4))
    (issue,) = [i for i in check(item).issues if i.code == "BELOW_GROUND"]
    assert issue.bone == "right_leg"
    # A flat foot is lowest a little before the leg is straight: atan(2 / 12) = 9.5 degrees.
    assert issue.time == pytest.approx(0.2, abs=0.05)
    assert "2.2 px" in issue.message
    assert f"{issue.time:.2f} s" in issue.message


def test_what_is_already_under_the_ground_at_rest_is_fine() -> None:
    data = humanoid()
    for element in data["elements"]:
        element["from"][1] -= 3
        element["to"][1] -= 3
    still = motion(spec([{"time": 0, "bones": {"head": {"rotation": [30, 0, 0]}}}]), data)
    assert "BELOW_GROUND" not in codes(still)


def test_full_turn_closes_a_loop() -> None:
    spin = turn("whole", (0, 0), (0.5, 180), (1, 360), interpolation="linear")
    assert "LOOP_JUMP" not in codes(spin)


def test_walk_is_clean_and_measured() -> None:
    report = check(walk())
    assert report.issues == ()
    assert report.rotation_range["right_leg"] == (70, 0, 0)
    assert report.lowest_point <= 0


def test_warnings_come_first_and_never_stop() -> None:
    report = check(turn("whole", (0, -200), channel="position"))
    severities = [issue.severity for issue in report.issues]
    assert severities == sorted(severities, key=[Severity.WARNING, Severity.INFO].index)


def test_new_rules_only_need_the_decorator() -> None:  # CA4
    @rule("ALWAYS")
    def always(measures: Measures) -> list[Issue]:
        return [Issue(code="ALWAYS", severity=Severity.INFO, message="here")]

    try:
        assert "ALWAYS" in codes(walk())
        with pytest.raises(ValueError, match="twice"):
            rule("ALWAYS")(always)
    finally:
        del RULES["ALWAYS"]


def test_unlinked_names_the_link_to_make() -> None:
    up = spec([{"time": 0, "bones": {"body": {"position": [0, 3, 0]}}}])
    found = [i for i in check(motion(up, parents={})).issues if i.code == "UNLINKED"]
    assert "right_leg" in {i.bone for i in found}
    assert any("parents {'right_leg': 'body'}" in i.message for i in found)


def test_a_layer_must_follow_what_it_covers() -> None:
    data = humanoid()
    extra = project(part("hat", [0, 24, 0], ([-4, 24, -4], [8, 8, 8]), inflate=0.5), name="hat")
    data["elements"] += extra["elements"]
    data["outliner"] += extra["outliner"]
    look = spec([{"time": 0, "bones": {"head": {"rotation": [0, 40, 0]}}}])
    found = check(motion(look, data)).issues
    assert [(i.code, i.bone) for i in found] == [("UNLINKED", "hat")]
    assert "{'hat': 'head'}" in found[0].message
    assert check(motion(look, data, parents=UPPER | {"hat": "head"})).issues == ()

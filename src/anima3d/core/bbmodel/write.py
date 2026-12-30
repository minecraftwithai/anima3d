"""Write animations and the new hierarchy into a Blockbench project (SPEC-006)."""

import copy
from collections.abc import Sequence
from typing import Any

from anima3d.core.bbmodel.names import stable_uuid
from anima3d.core.bbmodel.read import Json, walk_groups
from anima3d.core.motion.motion import Motion
from anima3d.core.motion.tracks import Keyframe, Track, bake
from anima3d.domain.model import Bone, Model

_INTERPOLATIONS = {"smooth": "catmullrom", "linear": "linear", "step": "step"}
_SNAPPING = 20
"""Timeline steps per second shown in Blockbench."""
_DECIMALS = 4
_TIME_DECIMALS = 5


def write_animations(source: Json, model: Model, motions: Sequence[Motion]) -> Json:
    """The project with its parts linked as in ``model`` and the animations inside.

    Args:
        source: The JSON the model was read from; it is not changed.
        model: The model after ``link_bones``.
        motions: The animations; one with the name of an existing animation takes its place.

    Returns:
        The new JSON. Everything anima3d does not know is copied as it is.
    """
    data = copy.deepcopy(source)
    _write_hierarchy(data, model)
    made = {motion.spec.name: _animation(model, motion) for motion in motions}
    animations = [made.pop(item.get("name"), item) for item in data.get("animations") or []]
    data["animations"] = [*animations, *made.values()]
    return data


def _write_hierarchy(data: Json, model: Model) -> None:
    root: list[Any] = data.setdefault("outliner", [])
    nodes: dict[str, Json] = {}
    homes: dict[str, list[Any]] = {}

    def visit(children: list[Any]) -> None:
        for child in children:
            if isinstance(child, dict) and child.get("uuid"):
                nodes[child["uuid"]] = child
                homes[child["uuid"]] = children
                visit(child.setdefault("children", []))

    visit(root)
    keys = {bone.name: bone.uuid for bone in model.bones}
    before = {group["uuid"]: parent for group, parent, _ in walk_groups(data)}
    # A new pivot takes the place of its first child, so the order in the list is kept.
    for bone in model.bones:
        if bone.uuid in nodes:
            _write_origin(data, nodes[bone.uuid], bone)
            continue
        parent = None if bone.parent is None else keys[bone.parent]
        home = root if parent is None else nodes[parent]["children"]
        node = _new_group(data, bone)
        spots = [
            home.index(nodes[child.uuid])
            for child in model.bones
            if child.parent == bone.name and child.uuid in nodes and homes[child.uuid] is home
        ]
        home.insert(min(spots, default=len(home)), node)
        nodes[bone.uuid], homes[bone.uuid] = node, home
        before[bone.uuid] = parent
        if bone.cubes:  # boxes that were outside any part
            node["children"] = [item for item in root if isinstance(item, str)]
            root[:] = [item for item in root if not isinstance(item, str)]
    for bone in model.bones:
        parent = None if bone.parent is None else keys[bone.parent]
        if before.get(bone.uuid) == parent:
            continue
        node = nodes[bone.uuid]
        homes[bone.uuid].remove(node)
        home = root if parent is None else nodes[parent]["children"]
        home.append(node)
        homes[bone.uuid] = home


def _new_group(data: Json, bone: Bone) -> Json:
    attributes: Json = {
        "name": bone.name,
        "uuid": bone.uuid,
        "origin": list(bone.origin),
        "rotation": list(bone.rotation),
        "export": True,
        "isOpen": True,
        "visibility": True,
    }
    if data.get("groups"):
        data["groups"].append(attributes)
        return {"uuid": bone.uuid, "isOpen": True, "children": []}
    return {**attributes, "children": []}


def _write_origin(data: Json, node: Json, bone: Bone) -> None:
    """Move the pivot of a group that already existed, when the spec asks for another."""
    for group in (node, *(g for g in data.get("groups") or [] if g.get("uuid") == bone.uuid)):
        if "origin" in group and tuple(group["origin"]) != bone.origin:
            group["origin"] = list(bone.origin)


def _number(value: float, decimals: int = _DECIMALS) -> float | int:
    rounded = round(value, decimals) + 0.0
    return int(rounded) if rounded.is_integer() else rounded


def _animation(model: Model, motion: Motion) -> Json:
    spec = motion.spec
    animators: Json = {}
    for track in motion.tracks:
        bone = model.bone(track.bone)
        animator = animators.setdefault(
            bone.uuid, {"name": bone.name, "type": "bone", "keyframes": []}
        )
        baked = bake(track, loop=spec.loop == "loop")
        animator["keyframes"] += [
            _keyframe(model.name, spec.name, baked, key) for key in baked.keyframes
        ]
    return {
        "uuid": stable_uuid(model.name, "animation", spec.name),
        "name": spec.name,
        "loop": spec.loop,
        "override": False,
        "length": _number(spec.length),
        "snapping": _SNAPPING,
        "selected": False,
        "anim_time_update": "",
        "blend_weight": "",
        "start_delay": "",
        "loop_delay": "",
        "animators": animators,
    }


def _keyframe(model: str, animation: str, track: Track, key: Keyframe) -> Json:
    time = _number(key.time, _TIME_DECIMALS)
    x, y, z = (_number(value) for value in key.value)
    out: Json = {
        "channel": track.channel,
        "data_points": [{"x": str(x), "y": str(y), "z": str(z)}],
        "uuid": stable_uuid(model, "keyframe", animation, track.bone, track.channel, time),
        "time": time,
        "color": -1,
        "interpolation": _INTERPOLATIONS[key.ease],
    }
    if track.channel == "scale":
        out["uniform"] = x == y == z
    return out

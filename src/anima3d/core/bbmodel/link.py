"""Link loose parts and add pivots, without changing how the model looks at rest (SPEC-002)."""

from collections.abc import Mapping

import numpy as np

from anima3d.core.bbmodel.names import stable_uuid
from anima3d.core.geometry import apply, bone_corners, bounds, contacts, rest_matrices
from anima3d.domain.animation import BoneGroup
from anima3d.domain.model import Bone, BoneInfo, Model, ModelInfo
from anima3d.errors import SpecError

_SAME = 1e-6


def link_bones(
    model: Model, parents: Mapping[str, str], groups: Mapping[str, BoneGroup] | None = None
) -> Model:
    """Put parts inside others, then create the pivots of ``groups``.

    Args:
        model: The model as read.
        parents: Child part -> parent part.
        groups: New pivots; each takes the place its children had.

    Returns:
        The model with the new hierarchy; no box moves at rest.

    Raises:
        SpecError: Unknown names, a cycle, or a link that would move a part at rest.
    """
    bones = {bone.name: bone for bone in model.bones}
    for child, parent in parents.items():
        for name in (child, parent):
            _check_name(name, bones, f"parents[{child!r}]")
        bones[child] = bones[child].model_copy(update={"parent": parent})
    _sorted(bones)  # a cycle in 'parents' is reported before the groups
    pending = dict(groups or {})
    while pending:
        ready = [n for n, g in pending.items() if not set(g.children) & (pending.keys() - {n})]
        if not ready:
            msg = f"groups {sorted(pending)} contain each other: a group cannot carry itself"
            raise SpecError(msg)
        name = ready[0]
        _add_group(model.name, bones, name, pending.pop(name))
    linked = model.model_copy(update={"bones": _sorted(bones)})
    _check_rest(model, linked)
    return linked


def _check_name(name: str, bones: Mapping[str, Bone], where: str) -> None:
    if name not in bones:
        msg = f"{where}: there is no part {name!r}; use one of {', '.join(sorted(bones))}"
        raise SpecError(msg)


def _add_group(model: str, bones: dict[str, Bone], name: str, group: BoneGroup) -> None:
    where = f"groups[{name!r}]"
    for child in group.children:
        _check_name(child, bones, where)
    if name in group.children:
        msg = f"{where} contains itself: remove it from 'children'"
        raise SpecError(msg)
    existing = bones.get(name)
    if existing is not None:
        # The project may already have this pivot: it was saved by anima3d and edited by hand.
        inside = {bone.name for bone in bones.values() if bone.parent == name}
        if existing.cubes or inside != set(group.children):
            msg = f"{where}: the model already has a part with this name, choose another"
            raise SpecError(msg)
        bones[name] = existing.model_copy(update={"origin": group.origin})
        return
    above = {bones[child].parent for child in group.children}
    if len(above) > 1:
        shown = ", ".join(f"{c} is in {bones[c].parent or 'the root'}" for c in group.children)
        msg = f"{where}: its children must share one parent, but {shown}; list only the outer ones"
        raise SpecError(msg)
    key = stable_uuid(model, "group", name)
    bones[name] = Bone(uuid=key, name=name, parent=above.pop(), origin=group.origin)
    for child in group.children:
        bones[child] = bones[child].model_copy(update={"parent": name})


def _sorted(bones: Mapping[str, Bone]) -> tuple[Bone, ...]:
    """Parents before children, otherwise in the original order."""
    done: dict[str, Bone] = {}
    pending = dict(bones)
    while pending:
        ready = [n for n, bone in pending.items() if bone.parent is None or bone.parent in done]
        if not ready:
            msg = f"parents: {', '.join(sorted(pending))} follow each other in a circle"
            raise SpecError(msg)
        for name in ready:
            done[name] = pending.pop(name)
    return tuple(done.values())


def _check_rest(before: Model, after: Model) -> None:
    old, new = rest_matrices(before), rest_matrices(after)
    for bone in before.bones:
        if np.allclose(old[bone.name], new[bone.name], atol=_SAME):
            continue
        turned = [n for n in after.ancestors(bone.name) if any(after.bone(n).rotation)]
        parent = turned[0] if turned else after.bone(bone.name).parent
        msg = (
            f"linking {bone.name!r} would move it at rest, because {parent!r} is rotated at rest. "
            f"Instead of a parent, create a group that carries both: groups {{'torso': "
            f"{{'origin': [pivot], 'children': [{parent!r}, {bone.name!r}]}}}}"
        )
        raise SpecError(msg)


def describe(model: Model) -> ModelInfo:
    """What the AI needs to animate ``model``: its parts, pivots, sizes and contacts."""
    rest = rest_matrices(model)
    touching = contacts(model)
    infos = []
    for bone in model.bones:
        corners = apply(rest[bone.name], bone_corners(bone))
        box = bounds(corners) if len(corners) else None
        low, high = ([round(float(v), 2) for v in side] for side in box) if box else (None, None)
        infos.append(
            BoneInfo(
                name=bone.name,
                parent=bone.parent,
                pivot=bone.origin,
                rest_rotation=bone.rotation,
                boxes=len(bone.cubes),
                low=None if low is None else (low[0], low[1], low[2]),
                high=None if high is None else (high[0], high[1], high[2]),
                touches=touching[bone.name],
            )
        )
    return ModelInfo(
        name=model.name,
        bones=tuple(infos),
        animations=model.animations,
        warnings=model.warnings,
    )

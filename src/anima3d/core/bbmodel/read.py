"""Read a Blockbench project into a :class:`Model` and its texture (SPEC-002)."""

import base64
import binascii
import io
import math
from collections.abc import Iterator, Mapping
from typing import Any

import numpy as np
from PIL import Image

from anima3d.core.bbmodel.names import stable_uuid
from anima3d.domain.base import RGBAImage, Vec3
from anima3d.domain.model import Bone, Cube, CubeFace, FaceUV, Model
from anima3d.errors import ModelError

OLDEST_FORMAT = 5
"""Older projects store the rotation signs in another way."""
LOOSE = "loose"
"""Group that receives the boxes that are not inside any part."""
_FLOAT_BOX_UV = {"modded_entity"}
"""Formats whose box UV uses sizes with decimals; the others round down."""

type Json = dict[str, Any]


def _vec(data: Mapping[str, Any], key: str, default: float = 0.0) -> Vec3:
    raw = data.get(key) or (default,) * 3
    try:
        x, y, z = (float(value) + 0.0 for value in raw)  # no -0.0
    except (TypeError, ValueError) as exc:
        msg = f"{data.get('name', 'an element')!r} has an invalid {key!r}: {raw!r}"
        raise ModelError(msg) from exc
    return (x, y, z)


def _check_format(data: Json) -> None:
    version = str((data.get("meta") or {}).get("format_version", ""))
    major = version.split(".", maxsplit=1)[0]
    if not major.isdigit():
        msg = "this is not a Blockbench project: 'meta.format_version' is missing"
        raise ModelError(msg)
    if int(major) < OLDEST_FORMAT:
        msg = (
            f"the project uses the old format {version}: open it in Blockbench 5 or newer and "
            "save it again"
        )
        raise ModelError(msg)


def _texture(data: Json) -> tuple[RGBAImage, tuple[float, float], list[str]]:
    """The first texture, the size its UVs are written for, and warnings."""
    textures = data.get("textures") or []
    if not textures:
        msg = "the model has no texture: add one in Blockbench or generate it with texture-gen"
        raise ModelError(msg)
    first = textures[0]
    head, _, payload = str(first.get("source", "")).partition(",")
    if not head.startswith("data:image") or not payload:
        msg = "the texture is not inside the project: in Blockbench, embed it and save again"
        raise ModelError(msg)
    try:
        with Image.open(io.BytesIO(base64.b64decode(payload))) as opened:
            image: RGBAImage = np.asarray(opened.convert("RGBA"), dtype=np.uint8)
    except (binascii.Error, OSError, ValueError) as exc:
        msg = f"the texture inside the project cannot be read: {exc}"
        raise ModelError(msg) from exc
    size = data.get("resolution") or {}
    width = first.get("uv_width") or size.get("width") or image.shape[1]
    height = first.get("uv_height") or size.get("height") or image.shape[0]
    warnings = []
    if len(textures) > 1:
        warnings.append(f"the model has {len(textures)} textures: the preview uses only the first")
    return image, (float(width), float(height)), warnings


def _box_uv(element: Json, size: Vec3) -> dict[CubeFace, tuple[float, float, float, float]]:
    """Minecraft's box layout: ``(u0, v0, u1, v1)`` of every face."""
    w, h, d = size
    u, v = (float(value) for value in (element.get("uv_offset") or (0, 0)))
    rects = {
        CubeFace.EAST: (0, d, d, d + h),
        CubeFace.WEST: (d + w, d, 2 * d + w, d + h),
        CubeFace.UP: (d + w, d, d, 0),
        CubeFace.DOWN: (d + 2 * w, 0, d + w, d),
        CubeFace.SOUTH: (2 * d + w, d, 2 * d + 2 * w, d + h),
        CubeFace.NORTH: (d, d, d + w, d + h),
    }
    if element.get("mirror_uv"):
        rects = {face: (u1, v0, u0, v1) for face, (u0, v0, u1, v1) in rects.items()}
        east, west = CubeFace.EAST, CubeFace.WEST
        rects[east], rects[west] = rects[west], rects[east]
    return {face: (u + u0, v + v0, u + u1, v + v1) for face, (u0, v0, u1, v1) in rects.items()}


def _faces(element: Json, size: Vec3, texel: tuple[float, float]) -> dict[CubeFace, FaceUV]:
    raw = element.get("faces") or {}
    box = _box_uv(element, size) if element.get("box_uv") else None
    out = {}
    for face in CubeFace:
        data = raw.get(face.value) or {}
        shown = data.get("enabled", True) and data.get("texture", 0) is not None
        if not shown or (box is None and "uv" not in data):
            continue
        u0, v0, u1, v1 = box[face] if box else (float(value) for value in data["uv"])
        uv = (u0 * texel[0], v0 * texel[1], u1 * texel[0], v1 * texel[1])
        turned = 0 if box else int(data.get("rotation") or 0)
        out[face] = FaceUV(uv=uv, rotation=turned)
    return out


def _cube(element: Json, texel: tuple[float, float], *, whole: bool) -> Cube:
    start, end = _vec(element, "from"), _vec(element, "to")
    inflate = float(element.get("inflate") or 0)
    stretch = _vec(element, "stretch", 1.0)
    low, high, size = [], [], []
    for a, b, factor in zip(start, end, stretch, strict=True):
        center, half = (a + b) / 2, ((b - a) / 2 + inflate) * factor
        low.append(center - half)
        high.append(center + half)
        size.append(math.floor(b - a + 1e-7) if whole else b - a)
    return Cube(
        start=(low[0], low[1], low[2]),
        end=(high[0], high[1], high[2]),
        origin=_vec(element, "origin"),
        rotation=_vec(element, "rotation"),
        faces=_faces(element, (size[0], size[1], size[2]), texel),
    )


def walk_groups(data: Json) -> Iterator[tuple[Json, str | None, list[Any]]]:
    """Every group of the project as ``(attributes, parent uuid, children)``, parents first.

    Blockbench 5 keeps the attributes in ``groups`` and only the tree in ``outliner``; texture-gen
    (and older files) keep them in the tree itself.
    """
    attributes = {group["uuid"]: group for group in data.get("groups") or []}
    pending = [(node, None) for node in data.get("outliner") or []]
    while pending:
        node, parent = pending.pop(0)
        if not isinstance(node, dict):
            continue
        group = {**attributes.get(node.get("uuid"), {}), **node}
        children = group.get("children") or []
        key = group.get("uuid")
        if "name" in group and key:
            yield group, parent, children
            pending += [(child, key) for child in children]


def parse_bbmodel(data: Json) -> tuple[Model, RGBAImage]:
    """Read a Blockbench project.

    Args:
        data: The JSON of a ``.bbmodel`` (format 5.0 or newer).

    Returns:
        The model, with its parts and boxes, and its first texture.

    Raises:
        ModelError: The project is too old, has no texture or no boxes, or repeats a part name.
    """
    _check_format(data)
    image, uv_size, warnings = _texture(data)
    texel = (image.shape[1] / uv_size[0], image.shape[0] / uv_size[1])
    whole = (data["meta"].get("model_format") or "") not in _FLOAT_BOX_UV
    name = str(data.get("name") or "model")

    cubes: dict[str, Cube] = {}
    skipped: set[str] = set()
    for element in data.get("elements") or []:
        kind = element.get("type", "cube")
        if kind != "cube":
            skipped.add(str(kind))
        elif element.get("visibility", True):
            cubes[element["uuid"]] = _cube(element, texel, whole=whole)
    if not cubes:
        msg = "the model has no visible boxes to animate"
        raise ModelError(msg)
    if skipped:
        warnings.append(
            f"not drawn in the preview (kept in the file): {', '.join(sorted(skipped))}"
        )

    bones: list[Bone] = []
    names: dict[str, str] = {}
    placed: set[str] = set()
    for group, parent, children in walk_groups(data):
        own = [child for child in children if isinstance(child, str)]
        placed.update(own)
        bones.append(
            Bone(
                uuid=group["uuid"],
                name=str(group["name"]),
                parent=None if parent is None else names[parent],
                origin=_vec(group, "origin"),
                rotation=_vec(group, "rotation"),
                cubes=tuple(cubes[key] for key in own if key in cubes),
            )
        )
        names[group["uuid"]] = str(group["name"])
    found = [bone.name for bone in bones]
    repeated = sorted({n for n in found if found.count(n) > 1})
    if repeated:
        msg = f"part names must be unique to be animated, rename in Blockbench: {repeated}"
        raise ModelError(msg)
    loose = tuple(cube for key, cube in cubes.items() if key not in placed)
    if loose:
        label = next(n for n in (LOOSE, *(f"{LOOSE}_{i}" for i in range(2, 999))) if n not in found)
        bones.append(Bone(uuid=stable_uuid(name, "group", label), name=label, cubes=loose))
        warnings.append(f"{len(loose)} boxes were outside any part: they are now in {label!r}")
    animations = tuple(str(item.get("name", "")) for item in data.get("animations") or [])
    model = Model(name=name, bones=tuple(bones), animations=animations, warnings=tuple(warnings))
    return model, image

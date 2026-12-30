"""Small models made by code, as Blockbench projects."""

import base64
import io
import uuid
from typing import Any

import numpy as np
from PIL import Image

COLORS = {
    "head": (214, 160, 120),
    "body": (60, 130, 200),
    "right_arm": (200, 70, 70),
    "left_arm": (240, 200, 70),
    "right_leg": (90, 60, 140),
    "left_leg": (70, 160, 90),
}


def _uuid(*names: object) -> str:
    return str(uuid.uuid5(uuid.NAMESPACE_DNS, "/".join(map(str, names))))


def texture(width: int = 64, height: int = 64, color: tuple[int, ...] = (200, 80, 60, 255)) -> str:
    image = np.zeros((height, width, 4), dtype=np.uint8)
    image[:] = color
    return encode(image)


def encode(image: np.ndarray) -> str:
    buffer = io.BytesIO()
    Image.fromarray(image).save(buffer, "PNG")
    return "data:image/png;base64," + base64.b64encode(buffer.getvalue()).decode()


def part(name: str, pivot: list[float], *boxes: tuple[list[float], list[float]], **extra: Any):
    """A part: its pivot and boxes as ``(from, size)``; ``uv`` places the boxes' texture."""
    return {"name": name, "pivot": pivot, "boxes": boxes, **extra}


def project(
    *parts: dict[str, Any],
    name: str = "dummy",
    source: str | None = None,
    size: tuple[int, int] = (64, 64),
) -> dict[str, Any]:
    """A project like the ones texture-gen writes: every part loose at the root."""
    elements, outliner = [], []
    for item in parts:
        children = []
        for index, (start, box) in enumerate(item["boxes"]):
            key = _uuid(name, item["name"], index)
            elements.append(
                {
                    "name": item["name"],
                    "type": "cube",
                    "uuid": key,
                    "box_uv": True,
                    "from": start,
                    "to": [a + b for a, b in zip(start, box, strict=True)],
                    "origin": item["pivot"],
                    "rotation": item.get("box_rotation", [0, 0, 0]),
                    "uv_offset": item.get("uv", [0, 0]),
                    "mirror_uv": item.get("mirror", False),
                    "inflate": item.get("inflate", 0),
                    "faces": {
                        f: {"uv": [0, 0, 1, 1], "texture": 0}
                        for f in ("north", "south", "east", "west", "up", "down")
                    },
                }
            )
            children.append(key)
        outliner.append(
            {
                "name": item["name"],
                "uuid": _uuid(name, item["name"]),
                "origin": item["pivot"],
                "rotation": item.get("rotation", [0, 0, 0]),
                "export": True,
                "isOpen": True,
                "visibility": True,
                "children": children,
            }
        )
    width, height = size
    return {
        "meta": {"format_version": "5.0", "model_format": "modded_entity", "box_uv": True},
        "name": name,
        "model_identifier": name,
        "resolution": {"width": width, "height": height},
        "elements": elements,
        "outliner": outliner,
        "textures": [
            {
                "name": f"{name}.png",
                "id": "0",
                "uuid": _uuid(name, "texture"),
                "uv_width": width,
                "uv_height": height,
                "source": source or texture(width, height),
            }
        ],
    }


def humanoid(name: str = "dummy") -> dict[str, Any]:
    """A zombie-sized mob, one color per part, with a face so its front is recognizable."""
    atlas = np.zeros((64, 64, 4), dtype=np.uint8)
    spots = {
        "head": (0, 0, 32, 16),
        "body": (16, 16, 24, 16),
        "right_arm": (40, 16, 16, 16),
        "left_arm": (32, 48, 16, 16),
        "right_leg": (0, 16, 16, 16),
        "left_leg": (16, 48, 16, 16),
    }
    for key, (u, v, w, h) in spots.items():
        atlas[v : v + h, u : u + w] = (*COLORS[key], 255)
    atlas[11:13, 9:11] = atlas[11:13, 13:15] = (20, 20, 30, 255)
    return project(
        part("head", [0, 24, 0], ([-4, 24, -4], [8, 8, 8]), uv=[0, 0]),
        part("body", [0, 24, 0], ([-4, 12, -2], [8, 12, 4]), uv=[16, 16]),
        part("right_arm", [5, 22, 0], ([4, 12, -2], [4, 12, 4]), uv=[40, 16]),
        part("left_arm", [-5, 22, 0], ([-8, 12, -2], [4, 12, 4]), uv=[32, 48]),
        part("right_leg", [2, 12, 0], ([0, 0, -2], [4, 12, 4]), uv=[0, 16]),
        part("left_leg", [-2, 12, 0], ([-4, 0, -2], [4, 12, 4]), uv=[16, 48]),
        name=name,
        source=encode(atlas),
    )


UPPER = {"head": "body", "right_arm": "body", "left_arm": "body"}
ALL_PARTS = ("body", "head", "right_arm", "left_arm", "right_leg", "left_leg")


def saved_by_blockbench(data: dict[str, Any]) -> dict[str, Any]:
    """The same project as Blockbench 5 writes it: attributes in ``groups``, tree apart."""
    groups, tree = [], []
    for node in data["outliner"]:
        # Seen in a file saved by Blockbench 5.2.4: "children" is there, but always empty.
        groups.append({**node, "children": [], "color": 0, "selected": False, "shade": True})
        tree.append({"uuid": node["uuid"], "isOpen": False, "children": node["children"]})
    return {**data, "groups": groups, "outliner": tree}

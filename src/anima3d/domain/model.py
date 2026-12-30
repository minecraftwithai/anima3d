"""The 3D model to animate: parts (bones), their boxes and where they turn (SPEC-002).

Blockbench's space: one unit is one texture pixel, ``y`` up, the ground at ``y = 0``; the mob
looks towards ``-z`` and ``+x`` is its right side.
"""

from enum import StrEnum

from pydantic import Field

from anima3d.domain.base import ZERO, DomainModel, Vec3


class CubeFace(StrEnum):
    """A face of a box, with Blockbench's names (``north`` is the mob's front)."""

    NORTH = "north"
    SOUTH = "south"
    EAST = "east"
    WEST = "west"
    UP = "up"
    DOWN = "down"


class FaceUV(DomainModel):
    """The texture rectangle shown on a face.

    ``uv`` is ``(u0, v0, u1, v1)`` in texture pixels: the corner at the top left of the face seen
    from outside, then the bottom right one (mirrored when an end is smaller than its start).
    """

    uv: tuple[float, float, float, float]
    rotation: int = 0


class Cube(DomainModel):
    """A box: two corners (already inflated) and its own rotation."""

    start: Vec3
    end: Vec3
    origin: Vec3 = ZERO
    rotation: Vec3 = ZERO
    faces: dict[CubeFace, FaceUV]


class Bone(DomainModel):
    """A part that moves: boxes around a pivot, maybe inside another part."""

    uuid: str
    name: str
    parent: str | None = None
    origin: Vec3 = ZERO
    rotation: Vec3 = ZERO
    cubes: tuple[Cube, ...] = ()


class Model(DomainModel):
    """A model: its parts, parents always before their children."""

    name: str
    bones: tuple[Bone, ...]
    animations: tuple[str, ...] = ()
    warnings: tuple[str, ...] = ()

    def bone(self, name: str) -> Bone:
        """The part called ``name``.

        Raises:
            KeyError: There is no such part.
        """
        for bone in self.bones:
            if bone.name == name:
                return bone
        raise KeyError(name)

    @property
    def names(self) -> tuple[str, ...]:
        """The names of the parts, parents first."""
        return tuple(bone.name for bone in self.bones)

    def ancestors(self, name: str) -> tuple[str, ...]:
        """The parents of ``name``, nearest first."""
        found: list[str] = []
        parent = self.bone(name).parent
        while parent is not None:
            found.append(parent)
            parent = self.bone(parent).parent
        return tuple(found)


class BoneInfo(DomainModel):
    """What the AI needs to know about a part."""

    name: str = Field(description="Name to use in poses.")
    parent: str | None = Field(description="Part it follows; null: loose.")
    pivot: Vec3 = Field(description="Point it turns around.")
    rest_rotation: Vec3 = Field(description="Rotation at rest, in degrees.")
    boxes: int = Field(description="How many boxes it has (0: a pivot only).")
    low: Vec3 | None = Field(description="Lowest corner [x, y, z] of its boxes at rest.")
    high: Vec3 | None = Field(description="Highest corner [x, y, z] of its boxes at rest.")
    touches: tuple[str, ...] = Field(description="Parts it is in contact with at rest.")


class ModelInfo(DomainModel):
    """The model, as described to the AI."""

    name: str
    bones: tuple[BoneInfo, ...]
    animations: tuple[str, ...] = Field(description="Animations already in the file.")
    warnings: tuple[str, ...]

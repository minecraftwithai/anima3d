"""What the movement rules look at: every part over the whole animation."""

from collections.abc import Mapping
from dataclasses import dataclass
from functools import cached_property

import numpy as np
from numpy.typing import NDArray

from anima3d.core.geometry import (
    Box,
    apply,
    bone_boxes,
    bone_corners,
    gap,
    rest_matrices,
)
from anima3d.core.motion.motion import Motion
from anima3d.domain.base import Matrix

RATE = 50
"""Instants measured per second (plus every pose)."""


@dataclass(frozen=True)
class Measures:
    """The animation sampled in time, with the places of every box."""

    motion: Motion

    @cached_property
    def times(self) -> list[float]:
        """The measured instants."""
        return self.motion.moments(RATE)

    @cached_property
    def poses(self) -> list[dict[str, Matrix]]:
        """Every part at each instant."""
        return [self.motion.at(time) for time in self.times]

    @cached_property
    def rest(self) -> dict[str, Matrix]:
        """Every part when nothing moves."""
        return rest_matrices(self.motion.model)

    @cached_property
    def corners(self) -> dict[str, NDArray[np.float64]]:
        """Part -> corners of its boxes as ``(instants, corners, 3)``; pivots are left out."""
        out = {}
        for bone in self.motion.model.bones:
            if bone.cubes:
                own = bone_corners(bone)
                out[bone.name] = np.stack([apply(pose[bone.name], own) for pose in self.poses])
        return out

    @cached_property
    def rest_corners(self) -> dict[str, NDArray[np.float64]]:
        """Part -> corners of its boxes at rest."""
        model = self.motion.model
        return {n: apply(self.rest[n], bone_corners(model.bone(n))) for n in self.corners}

    @cached_property
    def lowest(self) -> dict[str, NDArray[np.float64]]:
        """Part -> its lowest height at each instant."""
        return {name: points[:, :, 1].min(axis=1) for name, points in self.corners.items()}

    def rest_gap(self, first: str, second: str) -> float:
        """Distance between two parts at rest."""
        return self._gap(first, second, self.rest)

    def widest_gap(self, first: str, second: str) -> tuple[float, float]:
        """Largest distance between two parts and the instant it happens."""
        gaps = [self._gap(first, second, pose) for pose in self.poses]
        worst = int(np.argmax(gaps))
        return gaps[worst], self.times[worst]

    def drift(self, first: str, second: str) -> tuple[float, float]:
        """How far the second part leaves its place on the first one, and when."""
        still = np.linalg.inv(self.rest[first]) @ self.rest[second]
        corners = bone_corners(self.motion.model.bone(second))
        place = apply(still, corners)
        moved = [
            float(np.abs(apply(np.linalg.inv(pose[first]) @ pose[second], corners) - place).max())
            for pose in self.poses
        ]
        worst = int(np.argmax(moved))
        return moved[worst], self.times[worst]

    def _gap(self, first: str, second: str, pose: Mapping[str, Matrix]) -> float:
        # Seen from the first part, so that turning both together opens nothing.
        model = self.motion.model
        to_first = np.linalg.inv(pose[first]) @ pose[second]
        still: list[Box] = bone_boxes(model.bone(first), np.eye(4))
        return gap(still, bone_boxes(model.bone(second), to_first))

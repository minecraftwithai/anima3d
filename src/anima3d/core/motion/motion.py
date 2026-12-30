"""An animation applied to a model, ready to be asked about any instant."""

import math
from dataclasses import dataclass
from functools import cached_property

from anima3d.core.motion.tracks import Track, build_tracks, pose_at
from anima3d.domain.animation import AnimationSpec
from anima3d.domain.base import Matrix
from anima3d.domain.model import Model


@dataclass(frozen=True)
class Motion:
    """A model moving as a spec says."""

    model: Model
    spec: AnimationSpec

    @cached_property
    def tracks(self) -> tuple[Track, ...]:
        """The tracks of the animation (see :func:`build_tracks`)."""
        return build_tracks(self.spec, self.model)

    def at(self, time: float) -> dict[str, Matrix]:
        """Where every part is at ``time``.

        The last instant of a loop is shown as it was written, and not as the start.
        """
        loop = self.spec.loop == "loop" and time != self.spec.length
        return pose_at(self.tracks, self.model, time, loop=loop)

    def moments(self, rate: int) -> list[float]:
        """Even instants, ``rate`` per second, plus every pose, from 0 to the end."""
        steps = max(1, math.ceil(self.spec.length * rate))
        even = {self.spec.length * step / steps for step in range(steps + 1)}
        return sorted(even | {pose.time for pose in self.spec.full_poses()})

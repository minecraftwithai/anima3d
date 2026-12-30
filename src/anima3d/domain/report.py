"""The movement report (SPEC-005) and the results of the service (SPEC-007)."""

from enum import StrEnum
from pathlib import Path

from pydantic import Field

from anima3d.domain.base import DomainModel, Vec3
from anima3d.domain.model import ModelInfo


class Severity(StrEnum):
    """How much attention an issue deserves; none of them stops the animation."""

    WARNING = "warning"
    INFO = "info"


class Issue(DomainModel):
    """Something measured in the movement that may be a mistake."""

    code: str
    severity: Severity
    message: str = Field(description="What it is, where, when, and a suggestion.")
    bone: str | None = None
    time: float | None = None


class Report(DomainModel):
    """What was measured in one animation."""

    issues: tuple[Issue, ...] = ()
    lowest_point: float = Field(description="Lowest height reached (0 is the ground).")
    rotation_range: dict[str, Vec3] = Field(description="Degrees each part turned, per axis.")


class PoseResult(DomainModel):
    """A still pose, drawn."""

    preview_path: Path
    lowest_point: float


class DescribeResult(DomainModel):
    """A model at rest: its description and its picture."""

    info: ModelInfo
    preview_path: Path
    saved_as: str | None = Field(
        description="Name of the animations already made for this model, for load_spec."
    )


class ModelFile(DomainModel):
    """A ``.bbmodel`` found on disk."""

    path: Path
    animated: bool = Field(description="Made by anima3d (it already has animations).")


class AnimationResult(DomainModel):
    """The files of an animated model and the reports of what was just made."""

    name: str
    model_path: Path
    spec_path: Path
    filmstrips: dict[str, tuple[Path, ...]]
    gifs: dict[str, Path]
    reports: dict[str, Report]
    animations: tuple[str, ...] = Field(description="Every animation now in the model.")

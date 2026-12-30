"""Shared types and the base class of the domain models."""

import numpy as np
from numpy.typing import NDArray
from pydantic import BaseModel, ConfigDict

# Plain aliases (not ``type``): they stay inline in the JSON Schema.
Vec3 = tuple[float, float, float]
RGBAImage = NDArray[np.uint8]
"""An image as ``(height, width, 4)``."""
Matrix = NDArray[np.float64]
"""A 4x4 transform of model-space points (column vectors)."""

ZERO: Vec3 = (0.0, 0.0, 0.0)
ONE: Vec3 = (1.0, 1.0, 1.0)


class DomainModel(BaseModel):
    """Immutable, strict Pydantic model: unknown fields are rejected, assignment raises."""

    model_config = ConfigDict(frozen=True, extra="forbid", allow_inf_nan=False)

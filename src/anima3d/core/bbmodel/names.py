"""Stable identifiers for what anima3d adds to a project."""

import uuid

_NAMESPACE = uuid.UUID("3b0c0f0e-6d0a-4c53-9d0b-5f7c1f3a2e61")


def stable_uuid(*names: object) -> str:
    """The same UUID for the same names, always."""
    return str(uuid.uuid5(_NAMESPACE, "/".join(str(name) for name in names)))

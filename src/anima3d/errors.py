"""Project exception hierarchy.

Every error raised on purpose derives from :class:`Anima3dError`, so the adapters can show its
message. Messages must be actionable: say what is wrong and how to fix it.
"""


class Anima3dError(Exception):
    """Base class for all anima3d errors."""


class SpecError(Anima3dError):
    """The animation spec is invalid or does not fit the model."""


class ModelError(Anima3dError):
    """The ``.bbmodel`` cannot be read or used."""


class ConflictError(Anima3dError):
    """Writing would destroy work that anima3d did not make."""

"""Registry of movement rules: a new rule only needs the decorator."""

from collections.abc import Callable, Iterable

from anima3d.core.validation.measures import Measures
from anima3d.domain.report import Issue

type Rule = Callable[[Measures], Iterable[Issue]]

RULES: dict[str, Rule] = {}


def rule(code: str) -> Callable[[Rule], Rule]:
    """Register a rule under ``code``, the code of its issues."""

    def register(function: Rule) -> Rule:
        if code in RULES:
            msg = f"rule {code!r} is registered twice"
            raise ValueError(msg)
        RULES[code] = function
        return function

    return register

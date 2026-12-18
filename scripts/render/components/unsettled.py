"""The refusal shared by every component that shows a vote."""
from __future__ import annotations


class UnsettledVoteState(ValueError):
    """A vote in a state DESIGN.md has no form for yet. It stops the build: each
    of these states could print something false, so the owner settles them before
    a page shows such a vote."""

    def __init__(self, state: str, what: str) -> None:
        super().__init__(f'{what}. Not settled yet: TODOS.md "Apply DESIGN.md to the site", "States the rules leave open", ({state})')

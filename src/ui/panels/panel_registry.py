"""Registry mapping parser display-name -> panel class."""
from __future__ import annotations

from typing import Optional, Type

from .base_panel import BasePanel

_panels: dict[str, Type[BasePanel]] = {}


def register_panel(parser_name: str):
    """Class decorator registering a panel for a parser display name."""

    def deco(cls):
        _panels[parser_name] = cls
        return cls

    return deco


def panel_for(parser_name: str) -> Optional[Type[BasePanel]]:
    return _panels.get(parser_name)


def all_panels() -> dict[str, Type[BasePanel]]:
    return dict(_panels)

"""Registry mapping parser display-name -> panel class."""
from __future__ import annotations

from importlib import import_module
from typing import Optional, Type

from .base_panel import BasePanel

_panels: dict[str, Type[BasePanel]] = {}


def register_panel(parser_name: str):
    """Class decorator registering a panel for a parser display name."""

    def deco(cls):
        _panels[parser_name] = cls
        return cls

    return deco


def _ensure_loaded() -> None:
    """Import built-in panel packages so registration happens on demand.

    The packages' __init__ imports the concrete panel modules (statically
    visible to PyInstaller), which register themselves via @register_panel.
    """
    if _panels:
        return
    try:
        import_module(".hycommon", package=__package__)
    except ImportError:
        pass


def panel_for(parser_name: str) -> Optional[Type[BasePanel]]:
    _ensure_loaded()
    return _panels.get(parser_name)


def all_panels() -> dict[str, Type[BasePanel]]:
    _ensure_loaded()
    return dict(_panels)

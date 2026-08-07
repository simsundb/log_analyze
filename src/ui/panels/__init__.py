"""Panels package. Importing hycommon here makes the panel module statically
visible to PyInstaller and registers it via @register_panel."""
from . import hycommon  # noqa: F401

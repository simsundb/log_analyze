"""Panels package. Importing the built-in panel packages makes them statically
visible to PyInstaller and registers them via @register_panel."""
from . import hycommon  # noqa: F401
from . import hyframework  # noqa: F401

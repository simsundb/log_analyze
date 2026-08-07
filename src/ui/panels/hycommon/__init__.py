"""HyCommon analysis panel package.

Importing the panel module here makes it visible to static analysis
(PyInstaller) and registers it via @register_panel.
"""
from . import hycommon_panel  # noqa: F401

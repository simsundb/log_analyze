"""Parser package. Importing the built-in parser modules here makes them
visible to static analysis (PyInstaller) and registers them via the decorator.
"""
from . import hycommon_parser  # noqa: F401  (registers via @ParserRegistry.register)
from . import hyframework_parser  # noqa: F401

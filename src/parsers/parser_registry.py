"""Auto-discovery registry for parsers.

New parsers are picked up by import-time registration. To add a log type,
either decorate the parser class with :func:`register` inside its module and
make sure the module is imported, or subclass :class:`BaseParser` anywhere and
add it here.
"""
from __future__ import annotations

from importlib import import_module
from typing import Optional

from .base_parser import BaseParser


class ParserRegistry:
    _parsers: list[type[BaseParser]] = []

    @classmethod
    def register(cls, parser_cls: type[BaseParser]) -> type[BaseParser]:
        if parser_cls not in cls._parsers:
            cls._parsers.append(parser_cls)
        return parser_cls

    @classmethod
    def all(cls) -> list[type[BaseParser]]:
        # Lazy import of built-in parser modules so a plain registry import
        # never drags in parser dependencies.
        try:
            import_module("src.parsers.hycommon_parser")  # noqa: F401
        except ImportError:
            try:
                import_module("parsers.hycommon_parser")  # noqa: F401
            except ImportError:
                pass
        return list(cls._parsers)

    @classmethod
    def detect(cls, first_line: str) -> Optional[type[BaseParser]]:
        """Return the first parser that recognises ``first_line``."""
        for parser_cls in cls.all():
            try:
                if parser_cls().can_parse(first_line):
                    return parser_cls
            except Exception:
                continue
        return None

    @classmethod
    def by_name(cls, name: str) -> Optional[type[BaseParser]]:
        for parser_cls in cls.all():
            if parser_cls.display_name == name:
                return parser_cls
        return None

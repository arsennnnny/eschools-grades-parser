"""Позволяет запускать пакет через `python -m eschools_parser` на любой ОС."""

from __future__ import annotations

from .cli import main

if __name__ == "__main__":
    raise SystemExit(main())

#!/usr/bin/env python3
"""Entry point for the log analysis tool.

Usage:
    python main.py
"""
import multiprocessing
import os
import sys

# Required for PyInstaller-frozen apps on Windows/macOS: lets spawned
# (multiprocessing) workers boot correctly without re-running the GUI.
multiprocessing.freeze_support()

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from src.app import main

if __name__ == "__main__":
    raise SystemExit(main())

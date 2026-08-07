#!/usr/bin/env python3
"""Entry point for the log analysis tool.

Usage:
    python main.py
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from src.app import main

if __name__ == "__main__":
    raise SystemExit(main())

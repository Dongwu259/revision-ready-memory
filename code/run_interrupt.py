"""API key loader for the released scripts.

The published code only needs a DeepSeek API key for the flash-based steps.
Set DEEPSEEK_API_KEY in the environment; this shim replaces the authors'
private credential loader.
"""
from __future__ import annotations
import os

def load_key() -> str:
    key = os.environ.get("DEEPSEEK_API_KEY")
    if not key:
        raise SystemExit("Set DEEPSEEK_API_KEY (flash-based steps need it).")
    return key

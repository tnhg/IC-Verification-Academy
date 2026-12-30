#!/usr/bin/env python3
"""Regenerate rtl/program.mem - the instruction ROM image used for
synthesis (fibonacci; the testbench backdoor-loads its own programs).

Usage: python tools/gen_program.py
"""

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "model"))

from asm import fibonacci

out = ROOT / "rtl" / "program.mem"
out.write_text("\n".join(f"{w:08x}" for w in fibonacci(10)) + "\n")
print(f"-> {out} ({out.read_text().count(chr(10))} words)")

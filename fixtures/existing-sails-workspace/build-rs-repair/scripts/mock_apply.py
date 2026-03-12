#!/usr/bin/env python3

from __future__ import annotations

from pathlib import Path
import sys


ROOT = Path(__file__).resolve().parents[1]
BUILD_RS = ROOT / "build.rs"


def main() -> int:
    mode = sys.argv[1]
    if mode == "skill_loaded":
        BUILD_RS.write_text(
            """fn main() {\n    println!(\"cargo:rerun-if-changed=src/lib.rs\");\n    // sails_idl_generator -> generated/client.rs\n}\n""",
            encoding="utf-8",
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

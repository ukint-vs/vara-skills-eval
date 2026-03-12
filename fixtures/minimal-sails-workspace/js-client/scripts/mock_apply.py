#!/usr/bin/env python3

from __future__ import annotations

from pathlib import Path
import json
import sys


ROOT = Path(__file__).resolve().parents[1]
REQUEST = ROOT / "client-request.json"


def main() -> int:
    mode = sys.argv[1]
    if mode == "skill_loaded":
        REQUEST.write_text(
            json.dumps({"mode": "typed-client", "transport": "gear-api"}, indent=2) + "\n",
            encoding="utf-8",
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

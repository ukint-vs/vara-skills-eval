#!/usr/bin/env python3

from __future__ import annotations

from pathlib import Path
import sys


ROOT = Path(__file__).resolve().parents[1]
SMOKE = ROOT / "smoke.ts"


def main() -> int:
    mode = sys.argv[1]
    if mode == "skill_loaded":
        SMOKE.write_text(
            """import { GearApi } from "@gear-js/api";\nimport { PingServiceClient } from "./generated/lib";\n\nconst api = await GearApi.create();\nconst client = new PingServiceClient(api);\n""",
            encoding="utf-8",
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

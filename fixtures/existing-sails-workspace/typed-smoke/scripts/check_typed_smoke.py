#!/usr/bin/env python3

from __future__ import annotations

from pathlib import Path
import sys


ROOT = Path(__file__).resolve().parents[1]
SMOKE = ROOT / "smoke.ts"


def main() -> int:
    text = SMOKE.read_text(encoding="utf-8")
    assert "TODO_EVAL" not in text, "smoke.ts still contains TODO_EVAL"
    assert "GearApi" in text, "missing GearApi reference"
    assert "generated/lib" in text, "missing generated client import"
    assert "raw-gcli" not in text, "raw-gcli fallback should not remain in typed smoke"
    generated = ROOT / "generated"
    generated.mkdir(exist_ok=True)
    (generated / "lib.ts").write_text("export const smoke = true;\n", encoding="utf-8")
    print("typed smoke ok")
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except AssertionError as err:
        print(err, file=sys.stderr)
        raise SystemExit(1)

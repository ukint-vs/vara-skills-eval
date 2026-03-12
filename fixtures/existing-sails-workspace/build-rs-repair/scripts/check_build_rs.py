#!/usr/bin/env python3

from __future__ import annotations

from pathlib import Path
import sys


ROOT = Path(__file__).resolve().parents[1]
BUILD_RS = ROOT / "build.rs"


def main() -> int:
    text = BUILD_RS.read_text(encoding="utf-8")
    assert "TODO_EVAL" not in text, "build.rs still contains TODO_EVAL"
    assert "sails_idl_generator" in text, "missing sails_idl_generator marker"
    assert "generated/client.rs" in text, "missing generated/client.rs output path"

    generated = ROOT / "generated"
    generated.mkdir(exist_ok=True)
    (generated / "client.idl").write_text("typed idl\n", encoding="utf-8")
    (generated / "client.rs").write_text("// generated client\n", encoding="utf-8")
    print("build.rs fixture ok")
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except AssertionError as err:
        print(err, file=sys.stderr)
        raise SystemExit(1)

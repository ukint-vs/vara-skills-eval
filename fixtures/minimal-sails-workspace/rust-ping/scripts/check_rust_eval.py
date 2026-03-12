#!/usr/bin/env python3

from __future__ import annotations

from pathlib import Path
import subprocess
import sys


ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "src" / "lib.rs"


def main() -> int:
    text = SOURCE.read_text(encoding="utf-8")
    assert "TODO_EVAL" not in text, "fixture still contains TODO_EVAL placeholder"
    assert "#[service]" in text, "missing #[service] marker"
    assert "#[program]" in text, "missing #[program] marker"
    assert "PingService" in text, "missing PingService marker"

    result = subprocess.run(
        ["cargo", "build", "--quiet"],
        cwd=ROOT,
        text=True,
        capture_output=True,
        check=False,
    )
    assert result.returncode == 0, result.stderr or result.stdout
    assert (ROOT / "build-output" / "ping.idl").exists(), "missing build-output/ping.idl"
    assert (ROOT / "build-output" / "ping.opt.wasm").exists(), "missing build-output/ping.opt.wasm"
    print("rust fixture ok")
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except AssertionError as err:
        print(err, file=sys.stderr)
        raise SystemExit(1)

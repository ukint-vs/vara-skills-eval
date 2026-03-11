#!/usr/bin/env python3

from pathlib import Path
import sys


ROOT = Path(__file__).resolve().parents[1]


def require(path: Path) -> None:
    assert path.exists(), f"missing expected path: {path.relative_to(ROOT)}"


def main() -> int:
    require(ROOT / "README.md")
    require(ROOT / "PLAN.md")
    require(ROOT / "evals" / "knowledge")
    require(ROOT / "evals" / "design")
    require(ROOT / "evals" / "codegen")
    require(ROOT / "evals" / "workflow")
    require(ROOT / "evals" / "safety")
    require(ROOT / "fixtures" / "sails-rust")
    require(ROOT / "fixtures" / "js-client")
    require(ROOT / "judges")
    require(ROOT / "runner" / "run.sh")
    require(ROOT / "runner" / "judge.md")
    require(ROOT / "results" / ".gitkeep")
    print("repo layout ok")
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except AssertionError as err:
        print(err, file=sys.stderr)
        raise SystemExit(1)

#!/usr/bin/env python3

from pathlib import Path
import sys


ROOT = Path(__file__).resolve().parents[1]
EXPECTED_EVALS = (
    "ship-sails-app",
    "sails-new-app",
    "sails-feature-workflow",
    "sails-architecture",
    "sails-idl-client",
    "sails-gtest",
    "sails-local-smoke",
)


def require(path: Path) -> None:
    assert path.exists(), f"missing expected path: {path.relative_to(ROOT)}"


def main() -> int:
    evals_dir = ROOT / "evals"
    require(evals_dir)

    for name in EXPECTED_EVALS:
        path = evals_dir / f"{name}.yaml"
        require(path)
        text = path.read_text(encoding="utf-8")
        assert "expected_facts:" in text, f"{path.name} must include expected_facts"
        assert "fail_if:" in text, f"{path.name} must include fail_if"
        assert text.count("kind: factual") >= 1, f"{path.name} needs at least one factual eval"
        assert text.count("kind: builder-task") >= 2, (
            f"{path.name} needs at least two builder-task evals"
        )

    print("eval catalog ok")
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except AssertionError as err:
        print(err, file=sys.stderr)
        raise SystemExit(1)

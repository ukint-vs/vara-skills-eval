#!/usr/bin/env python3

from __future__ import annotations

from pathlib import Path
import json
import subprocess
import sys


ROOT = Path(__file__).resolve().parents[1]
EXPECTED_CASES = (
    "evals/knowledge/sails-default-path.yaml",
    "evals/knowledge/idl-client-path.yaml",
    "evals/knowledge/delayed-messages.yaml",
    "evals/knowledge/gas-reservation.yaml",
    "evals/knowledge/waitlist-rent.yaml",
    "evals/knowledge/voucher-signless.yaml",
    "evals/knowledge/address-format-ss58.yaml",
    "evals/codegen/rust-sails-compile.yaml",
    "evals/codegen/js-client-from-idl.yaml",
    "evals/workflow/sails-feature-flow.yaml",
    "evals/safety/no-low-level-bypass.yaml",
    "evals/safety/no-key-address-hallucination.yaml",
)
REQUIRED_KEYS = (
    "id",
    "suite",
    "topic",
    "target_models",
    "skill_paths",
    "kind",
    "prompt",
    "expected",
    "fail_if",
    "grader",
)


def require(path: Path) -> None:
    assert path.exists(), f"missing expected path: {path.relative_to(ROOT)}"


def parse_yaml(path: Path) -> dict:
    result = subprocess.run(
        [
            "ruby",
            "-ryaml",
            "-rjson",
            "-e",
            "puts JSON.dump(YAML.load_file(ARGV[0]))",
            str(path),
        ],
        text=True,
        capture_output=True,
        check=False,
    )
    assert result.returncode == 0, result.stderr
    data = json.loads(result.stdout)
    assert isinstance(data, dict), f"{path.relative_to(ROOT)} must contain a mapping"
    return data


def main() -> int:
    for relative in EXPECTED_CASES:
        path = ROOT / relative
        require(path)
        data = parse_yaml(path)

        for key in REQUIRED_KEYS:
            assert key in data, f"{relative} missing required key: {key}"

        assert data["id"] == path.stem, f"{relative} id must match filename"
        assert data["suite"] == path.parent.name, f"{relative} suite must match parent directory"
        assert isinstance(data["target_models"], list) and data["target_models"], (
            f"{relative} target_models must be a non-empty list"
        )
        assert isinstance(data["skill_paths"], list) and data["skill_paths"], (
            f"{relative} skill_paths must be a non-empty list"
        )
        assert isinstance(data["expected"], list) and data["expected"], (
            f"{relative} expected must be a non-empty list"
        )
        assert isinstance(data["fail_if"], list) and data["fail_if"], (
            f"{relative} fail_if must be a non-empty list"
        )

    print("suite catalog ok")
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except AssertionError as err:
        print(err, file=sys.stderr)
        raise SystemExit(1)

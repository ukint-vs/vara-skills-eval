#!/usr/bin/env python3

from pathlib import Path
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


def require(path: Path) -> None:
    assert path.exists(), f"missing expected path: {path.relative_to(ROOT)}"


def main() -> int:
    for relative in EXPECTED_CASES:
        require(ROOT / relative)

    print("suite catalog ok")
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except AssertionError as err:
        print(err, file=sys.stderr)
        raise SystemExit(1)

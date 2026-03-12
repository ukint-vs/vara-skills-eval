#!/usr/bin/env python3

from __future__ import annotations

from pathlib import Path
import json
import subprocess
import sys
import tempfile


ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "runner" / "run.sh"
RUST_FIXTURE = ROOT / "fixtures" / "sails-rust" / "README.md"
JS_FIXTURE = ROOT / "fixtures" / "js-client" / "README.md"
RUST_EVAL = ROOT / "evals" / "codegen" / "rust-sails-compile.yaml"


def main() -> int:
    assert SCRIPT.exists(), "missing expected path: runner/run.sh"
    assert RUST_FIXTURE.exists(), "missing expected path: fixtures/sails-rust/README.md"
    assert JS_FIXTURE.exists(), "missing expected path: fixtures/js-client/README.md"

    rust_fixture = RUST_FIXTURE.read_text(encoding="utf-8")
    assert "cargo" in rust_fixture and "idl" in rust_fixture.lower(), rust_fixture

    js_fixture = JS_FIXTURE.read_text(encoding="utf-8")
    assert "sails-js" in js_fixture.lower() and "idl" in js_fixture.lower(), js_fixture

    with tempfile.TemporaryDirectory() as tmpdir:
        out_dir = Path(tmpdir)
        result = subprocess.run(
            [
                "bash",
                str(SCRIPT),
                "--eval",
                str(RUST_EVAL),
                "--backend",
                "mock",
                "--model",
                "mock-model",
                "--no-baseline",
                "--output-dir",
                str(out_dir),
            ],
            cwd=ROOT,
            text=True,
            capture_output=True,
            check=False,
        )
        assert result.returncode == 0, result.stderr

        result_json_path = None
        for line in result.stdout.splitlines():
            if line.startswith("RESULT_JSON="):
                result_json_path = Path(line.split("=", 1)[1].strip())

        assert result_json_path and result_json_path.exists(), "missing artifact result JSON"
        data = json.loads(result_json_path.read_text(encoding="utf-8"))
        assert data["evals"][0]["artifact"]["status"] == "not-run", data
        assert data["evals"][0]["artifact"]["fixture_dir"] == "fixtures/sails-rust", data
        assert data["evals"][0]["artifact"]["contract"] == "fixtures/sails-rust/README.md", data
        assert data["summary"]["artifact_not_run"] == 1, data["summary"]

    print("artifact fixtures ok")
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except AssertionError as err:
        print(err, file=sys.stderr)
        raise SystemExit(1)

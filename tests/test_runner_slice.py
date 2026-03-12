#!/usr/bin/env python3

from __future__ import annotations

from pathlib import Path
import json
import subprocess
import sys
import tempfile


ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "runner" / "run.sh"


def main() -> int:
    assert SCRIPT.exists(), "missing expected path: runner/run.sh"

    with tempfile.TemporaryDirectory() as tmpdir:
        out_dir = Path(tmpdir)
        result = subprocess.run(
            [
                "bash",
                str(SCRIPT),
                "--skill",
                "sails-architecture",
                "--backend",
                "mock",
                "--model",
                "mock-model",
                "--kind",
                "builder-task",
                "--limit",
                "1",
                "--output-dir",
                str(out_dir),
            ],
            cwd=ROOT,
            text=True,
            capture_output=True,
            check=False,
        )
        assert result.returncode == 0, result.stderr
        stdout = result.stdout
        assert "RESULT_JSON=" in stdout, stdout
        assert "REPORT_MD=" in stdout, stdout

        result_json_path = None
        report_md_path = None
        for line in stdout.splitlines():
            if line.startswith("RESULT_JSON="):
                result_json_path = Path(line.split("=", 1)[1].strip())
            if line.startswith("REPORT_MD="):
                report_md_path = Path(line.split("=", 1)[1].strip())

        assert result_json_path and result_json_path.exists(), "missing result JSON output"
        assert report_md_path and report_md_path.exists(), "missing markdown report output"

        data = json.loads(result_json_path.read_text(encoding="utf-8"))
        assert data["skill"] == "sails-architecture"
        assert data["model"] == "mock-model"
        assert data["backend"] == "mock"
        assert data["eval_file"] == "evals/sails-architecture.yaml"
        assert data["skill_path"] == "skills/sails-architecture/SKILL.md"
        assert data["skill_paths"] == ["skills/sails-architecture/SKILL.md"]
        assert len(data["evals"]) == 1
        assert data["summary"]["skill_loaded_pass"] >= data["summary"]["baseline_pass"]

        report = report_md_path.read_text(encoding="utf-8")
        assert "sails-architecture" in report
        assert "mock-model" in report

    print("runner slice ok")
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except AssertionError as err:
        print(err, file=sys.stderr)
        raise SystemExit(1)

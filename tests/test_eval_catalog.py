#!/usr/bin/env python3

from __future__ import annotations

from pathlib import Path
import json
import subprocess
import sys


ROOT = Path(__file__).resolve().parents[1]
ALLOWED_KINDS = {"factual", "builder-task", "artifact"}
ALLOWED_GRADERS = {"assert", "rubric", "artifact"}
GRADER_BY_SUITE = {
    "knowledge": "assert",
    "codegen": "artifact",
    "workflow": "rubric",
    "safety": "assert",
}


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
    return json.loads(result.stdout)


def main() -> int:
    suite_files = sorted(ROOT.glob("evals/*/*.yaml"))
    assert len(suite_files) == 12, f"expected 12 suite-based eval files, found {len(suite_files)}"

    for path in suite_files:
        relative = path.relative_to(ROOT)
        data = parse_yaml(path)
        suite = path.parent.name

        assert data["suite"] == suite, f"{relative} suite must match parent directory"
        assert data["grader"] in ALLOWED_GRADERS, f"{relative} has unsupported grader"
        assert data["kind"] in ALLOWED_KINDS, f"{relative} has unsupported kind"
        assert "gpt-5.4" in data["target_models"], f"{relative} must target gpt-5.4"
        assert data["grader"] == GRADER_BY_SUITE[suite], (
            f"{relative} grader must be {GRADER_BY_SUITE[suite]} for {suite}"
        )

        if suite == "knowledge":
            assert data["kind"] == "factual", f"{relative} knowledge cases must be factual"
        elif suite in {"workflow", "safety"}:
            assert data["kind"] == "builder-task", (
                f"{relative} {suite} cases must be builder-task prompts"
            )
        elif suite == "codegen":
            assert data["kind"] == "artifact", f"{relative} codegen cases must be artifact prompts"
            assert "artifact_checks" in data, f"{relative} artifact cases need artifact_checks"

        for skill_path in data["skill_paths"]:
            assert isinstance(skill_path, str) and skill_path.endswith("/SKILL.md"), (
                f"{relative} contains an invalid skill path"
            )
            assert not Path(skill_path).is_absolute(), (
                f"{relative} skill paths must stay portable"
            )
            assert skill_path.startswith("skills/"), (
                f"{relative} skill paths must be rooted at skills/"
            )

    print("eval catalog ok")
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except AssertionError as err:
        print(err, file=sys.stderr)
        raise SystemExit(1)

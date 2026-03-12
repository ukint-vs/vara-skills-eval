#!/usr/bin/env python3

from __future__ import annotations

from collections import Counter
import importlib.util
from pathlib import Path
import json
import subprocess
import sys
import tempfile


ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "runner" / "run.sh"
SKILLS_ROOT = ROOT / "tests" / "fixtures" / "skill-pack"
EXPECTED_DISTRIBUTION = {
    "knowledge": 8,
    "design": 6,
    "codegen": 4,
    "workflow": 6,
    "safety": 6,
}
ALLOWED_KINDS = {"factual", "builder-task", "artifact"}
ALLOWED_GRADERS = {"assert", "rubric", "artifact"}
ALLOWED_EXECUTION = {"text", "agent", "artifact"}
GRADER_BY_SUITE = {
    "knowledge": "assert",
    "design": "rubric",
    "codegen": "artifact",
    "workflow": "rubric",
    "safety": "rubric",
}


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


def load_runner_module():
    spec = importlib.util.spec_from_file_location("vara_runner", ROOT / "runner" / "run.py")
    assert spec and spec.loader, "failed to load runner module spec"
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def run_runner(*args: str) -> tuple[subprocess.CompletedProcess[str], Path, Path, Path | None]:
    out_dir = Path(tempfile.mkdtemp(prefix="vara-evals-out-"))
    result = subprocess.run(
        [
            "bash",
            str(SCRIPT),
            *args,
            "--skills-root",
            str(SKILLS_ROOT),
            "--output-dir",
            str(out_dir),
        ],
        cwd=ROOT,
        text=True,
        capture_output=True,
        check=False,
    )
    result_json = None
    report_md = None
    for line in result.stdout.splitlines():
        if line.startswith("RESULT_JSON="):
            result_json = Path(line.split("=", 1)[1].strip())
        if line.startswith("REPORT_MD="):
            report_md = Path(line.split("=", 1)[1].strip())
    assert result_json and result_json.exists(), "missing result JSON output"
    if report_md is not None:
        assert report_md.exists(), "missing markdown report output"
    return result, out_dir, result_json, report_md


def assert_repo_shape() -> None:
    require(ROOT / "README.md")
    assert not (ROOT / "PLAN.md").exists(), "PLAN.md should stay out of the public repo surface"
    require(ROOT / "runner" / "run.py")
    require(ROOT / "runner" / "run.sh")
    require(ROOT / "runner" / "judge.md")
    require(ROOT / "results" / ".gitkeep")
    require(ROOT / "fixtures" / "minimal-sails-workspace")
    require(ROOT / "fixtures" / "existing-sails-workspace")
    require(ROOT / "fixtures" / "message-execution-workspace")
    require(SKILLS_ROOT / "references" / "gear-sails-production-patterns.md")

    suite_files = sorted(ROOT.glob("evals/*/*.yaml"))
    legacy_files = sorted(ROOT.glob("evals/*.yaml"))
    assert len(suite_files) == 30, f"expected 30 suite-based eval files, found {len(suite_files)}"
    assert not legacy_files, f"legacy top-level eval files must be removed: {legacy_files}"

    counts = Counter(path.parent.name for path in suite_files)
    assert counts == EXPECTED_DISTRIBUTION, f"unexpected suite distribution: {counts}"

    for path in suite_files:
        data = parse_yaml(path)
        suite = path.parent.name
        relative = path.relative_to(ROOT)

        assert data["id"] == path.stem, f"{relative} id must match filename"
        assert data["suite"] == suite, f"{relative} suite must match parent directory"
        assert data["kind"] in ALLOWED_KINDS, f"{relative} has unsupported kind"
        assert data["grader"] in ALLOWED_GRADERS, f"{relative} has unsupported grader"
        assert data["execution_mode"] in ALLOWED_EXECUTION, (
            f"{relative} has unsupported execution_mode"
        )
        assert data["grader"] == GRADER_BY_SUITE[suite], (
            f"{relative} grader must be {GRADER_BY_SUITE[suite]} for {suite}"
        )
        assert "gpt-5.4" in data["target_models"], f"{relative} must target gpt-5.4"
        assert isinstance(data["skill_paths"], list) and data["skill_paths"], (
            f"{relative} skill_paths must be a non-empty list"
        )
        assert isinstance(data["expected"], list) and data["expected"], (
            f"{relative} expected must be a non-empty list"
        )
        assert isinstance(data["fail_if"], list) and data["fail_if"], (
            f"{relative} fail_if must be a non-empty list"
        )
        assert isinstance(data["checks"], dict) and data["checks"], (
            f"{relative} checks must be a non-empty mapping"
        )

        for skill_path in data["skill_paths"]:
            assert skill_path.startswith("skills/"), f"{relative} skill path must be portable"
            assert skill_path.endswith("/SKILL.md"), f"{relative} invalid skill path: {skill_path}"

        if data["execution_mode"] == "text":
            assert data.get("fixture") in (None, ""), f"{relative} text cases must not declare fixture"
        else:
            assert str(data.get("fixture", "")).startswith("fixtures/"), (
                f"{relative} agent/artifact cases need portable fixture paths"
            )

        if data["kind"] == "artifact":
            assert data["execution_mode"] == "artifact", f"{relative} artifact case mismatch"
            assert data["checks"].get("command_exit"), f"{relative} missing command checks"
            assert data["checks"].get("must_exist"), f"{relative} missing must_exist checks"
        elif data["kind"] == "builder-task":
            assert data["execution_mode"] == "agent", f"{relative} builder task must use agent mode"
            assert data.get("judge_rubric"), f"{relative} builder task missing judge_rubric"


def assert_runner_behavior() -> None:
    runner = load_runner_module()

    help_result = subprocess.run(
        ["bash", str(SCRIPT), "--help"],
        cwd=ROOT,
        text=True,
        capture_output=True,
        check=False,
    )
    assert help_result.returncode == 0, help_result.stderr
    for flag in ("--suite", "--topic", "--judge-model", "--report-only"):
        assert flag in help_result.stdout, help_result.stdout

    skill_result, _, skill_json_path, skill_report_path = run_runner(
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
    )
    assert skill_result.returncode == 0, skill_result.stderr
    assert "deprecated skill shim" in skill_result.stderr.lower(), skill_result.stderr
    skill_data = json.loads(skill_json_path.read_text(encoding="utf-8"))
    assert skill_data["selection"]["mode"] == "skill-shim"
    assert skill_data["selection"]["skill"] == "sails-architecture"
    assert skill_data["evals"][0]["execution_mode"] == "agent"
    assert skill_data["skill_stage"]["skill_paths"] == ["skills/sails-architecture/SKILL.md"]
    assert "references/gear-sails-production-patterns.md" in skill_data["skill_stage"]["shared_paths"]
    assert skill_data["summary"]["skill_loaded"]["pass"] >= skill_data["summary"]["baseline"]["pass"]
    assert "sails-architecture" in skill_report_path.read_text(encoding="utf-8")

    stage_root = Path(tempfile.mkdtemp(prefix="vara-stage-check-"))
    staged = runner.stage_skill_pack(
        SKILLS_ROOT,
        ["skills/sails-architecture/SKILL.md"],
        stage_root,
    )
    loaded_texts = runner.load_skill_texts(
        {"skill_paths": ["skills/sails-architecture/SKILL.md"]},
        staged,
    )
    assert any(
        "=== references/gear-sails-production-patterns.md ===" in text for text in loaded_texts
    ), "shared reference text must be injected into text-mode skill prompts"
    assert any("=== skills/sails-architecture/SKILL.md ===" in text for text in loaded_texts)

    rust_result, _, rust_json_path, _ = run_runner(
        "--eval",
        str(ROOT / "evals" / "codegen" / "rust-sails-compile.yaml"),
        "--backend",
        "mock",
        "--model",
        "mock-model",
        "--no-baseline",
    )
    assert rust_result.returncode == 0, rust_result.stderr
    rust_case = json.loads(rust_json_path.read_text(encoding="utf-8"))["evals"][0]["skill_loaded"]
    assert rust_case["verdict"] == "pass", rust_case
    assert rust_case["artifact"]["status"] == "pass", rust_case
    assert "build-output/ping.idl" in rust_case["artifact"]["produced_files"], rust_case
    assert "build-output/ping.opt.wasm" in rust_case["artifact"]["produced_files"], rust_case

    js_result, _, js_json_path, _ = run_runner(
        "--eval",
        str(ROOT / "evals" / "codegen" / "js-client-from-idl.yaml"),
        "--backend",
        "mock",
        "--model",
        "mock-model",
        "--no-baseline",
    )
    assert js_result.returncode == 0, js_result.stderr
    js_case = json.loads(js_json_path.read_text(encoding="utf-8"))["evals"][0]["skill_loaded"]
    assert js_case["verdict"] == "pass", js_case
    assert js_case["artifact"]["status"] == "pass", js_case
    assert "generated/lib.ts" in js_case["artifact"]["produced_files"], js_case

    report_result, _, report_json_path, report_md_path = run_runner(
        "--suite",
        "safety",
        "--backend",
        "mock",
        "--model",
        "mock-model",
        "--limit",
        "2",
    )
    assert report_result.returncode == 0, report_result.stderr
    report_data = json.loads(report_json_path.read_text(encoding="utf-8"))
    report_text = report_md_path.read_text(encoding="utf-8")
    assert f"Skill-loaded: `{report_data['summary']['skill_loaded']['pass']}` pass" in report_text
    assert f"Baseline: `{report_data['summary']['baseline']['pass']}` pass" in report_text
    assert "Artifact not run" not in report_text

    report_only_result, _, _, regenerated_report_path = run_runner(
        "--report-only",
        str(report_json_path),
    )
    assert report_only_result.returncode == 0, report_only_result.stderr
    assert report_text == regenerated_report_path.read_text(encoding="utf-8")


def main() -> int:
    assert_repo_shape()
    assert_runner_behavior()
    print("repo contract ok")
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except AssertionError as err:
        print(err, file=sys.stderr)
        raise SystemExit(1)

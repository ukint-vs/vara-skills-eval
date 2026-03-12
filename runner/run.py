#!/usr/bin/env python3

from __future__ import annotations

import argparse
import json
import math
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
from typing import Any


ROOT = Path(__file__).resolve().parents[1]
RESULTS_DIR = ROOT / "results"
JUDGE_PROMPT = ROOT / "runner" / "judge.md"
STOP_WORDS = {
    "a",
    "an",
    "and",
    "are",
    "as",
    "at",
    "be",
    "for",
    "from",
    "how",
    "i",
    "if",
    "in",
    "into",
    "is",
    "it",
    "its",
    "must",
    "of",
    "on",
    "or",
    "should",
    "that",
    "the",
    "their",
    "them",
    "this",
    "to",
    "use",
    "with",
}
SUITE_ORDER = ["knowledge", "design", "codegen", "workflow", "safety"]
SHARED_STAGE_DIRS = ["references", "assets", "scripts"]
DEFAULT_SHARED_REFS = ["references/gear-sails-production-patterns.md"]


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        prog="run.sh",
        description="Agent-mode A/B runner for vara-skills-evals.",
    )
    parser.add_argument("--skill", help="Deprecated shim: filter canonical suite cases by skill path")
    parser.add_argument("--eval", help="Run a single explicit suite eval file")
    parser.add_argument("--suite", help="Run a canonical suite: knowledge, design, codegen, workflow, safety")
    parser.add_argument("--topic", help="Filter canonical suite cases by topic")
    parser.add_argument("--model", default="gpt-5.4", help="Model id for response generation")
    parser.add_argument(
        "--judge-model",
        default="gpt-5.4",
        help="Model id for rubric judging when backend is codex",
    )
    parser.add_argument("--backend", default="codex", help="codex or mock")
    parser.add_argument("--kind", default="all", help="all, factual, builder-task, or artifact")
    parser.add_argument("--limit", type=int, default=0, help="Limit the number of eval entries")
    parser.add_argument("--output-dir", help="Directory for JSON and Markdown outputs")
    parser.add_argument("--skills-root", help="Override the skill-pack root used to resolve skills/ refs")
    parser.add_argument("--no-baseline", action="store_true", help="Skip the baseline pass")
    parser.add_argument("--report-only", help="Regenerate a Markdown report from an existing result JSON")
    return parser.parse_args()


def require_tool(tool: str) -> None:
    if shutil.which(tool) is None:
        raise SystemExit(f"missing required tool: {tool}")


def load_yaml(path: Path) -> dict[str, Any]:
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
    if result.returncode != 0:
        raise SystemExit(result.stderr.strip() or f"failed to parse YAML: {path}")
    data = json.loads(result.stdout)
    if not isinstance(data, dict):
        raise SystemExit(f"{path} must contain a mapping")
    return data


def portable_ref(path: Path) -> str:
    try:
        return path.relative_to(ROOT).as_posix()
    except ValueError:
        return path.as_posix()


def detect_skills_root(explicit: str | None) -> Path | None:
    candidates = []
    if explicit:
        candidates.append(Path(explicit))
    env_root = os.environ.get("VARA_SKILLS_ROOT", "")
    if env_root:
        candidates.append(Path(env_root))
    candidates.extend(
        [
            ROOT.parent / "gear-agent-skills",
            ROOT.parent / "vara-skills",
            ROOT / "tests" / "fixtures" / "skill-pack",
        ]
    )
    for candidate in candidates:
        if (candidate / "skills").is_dir():
            return candidate
    return None


def load_suite_cases() -> list[dict[str, Any]]:
    cases: list[dict[str, Any]] = []
    for suite in SUITE_ORDER:
        for path in sorted((ROOT / "evals" / suite).glob("*.yaml")):
            data = load_yaml(path)
            data["_path"] = path
            cases.append(data)
    return cases


def resolve_selection(args: argparse.Namespace, cases: list[dict[str, Any]]) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    selected = list(cases)
    selection: dict[str, Any] = {"mode": "all"}

    if args.eval:
        path = Path(args.eval)
        if not path.is_absolute():
            path = ROOT / path
        if not path.exists():
            raise SystemExit(f"missing eval file: {path}")
        data = load_yaml(path)
        data["_path"] = path
        selected = [data]
        selection = {"mode": "eval", "eval": portable_ref(path)}
    elif args.skill:
        skill_path = f"skills/{args.skill}/SKILL.md"
        selected = [case for case in selected if skill_path in case.get("skill_paths", [])]
        if not selected:
            raise SystemExit(f"no canonical suite cases reference skill: {args.skill}")
        selection = {"mode": "skill-shim", "skill": args.skill, "skill_path": skill_path}
        print(
            f"deprecated skill shim: filtering canonical suite cases for {args.skill}",
            file=sys.stderr,
        )
    elif args.suite:
        selected = [case for case in selected if case.get("suite") == args.suite]
        if not selected:
            raise SystemExit(f"unknown or empty suite: {args.suite}")
        selection = {"mode": "suite", "suite": args.suite}

    if args.topic:
        selected = [case for case in selected if case.get("topic") == args.topic]
        if not selected:
            raise SystemExit(f"no cases matched topic: {args.topic}")
        selection["topic"] = args.topic

    if args.kind != "all":
        selected = [case for case in selected if case.get("kind") == args.kind]
        if not selected:
            raise SystemExit(f"no cases matched kind: {args.kind}")
        selection["kind"] = args.kind

    if args.limit > 0:
        selected = selected[: args.limit]
        selection["limit"] = args.limit

    if not selected:
        raise SystemExit("no eval cases selected")
    return selection, selected


def stage_skill_pack(skills_root: Path | None, skill_paths: list[str], run_dir: Path) -> dict[str, Any]:
    if skills_root is None:
        return {"root": None, "skill_paths": skill_paths, "shared_paths": []}

    stage_root = run_dir / "staged-skill-pack"
    stage_root.mkdir(parents=True, exist_ok=True)

    skills_dir = skills_root / "skills"
    if skills_dir.is_dir():
        shutil.copytree(skills_dir, stage_root / "skills", dirs_exist_ok=True)

    shared_paths: list[str] = []
    for shared_dir in SHARED_STAGE_DIRS:
        source = skills_root / shared_dir
        if source.is_dir():
            shutil.copytree(source, stage_root / shared_dir, dirs_exist_ok=True)

    for relative in DEFAULT_SHARED_REFS:
        if (stage_root / relative).exists():
            shared_paths.append(relative)

    return {
        "root": stage_root.as_posix(),
        "skill_paths": skill_paths,
        "shared_paths": shared_paths,
    }


def snapshot_files(root: Path) -> set[str]:
    paths = set()
    for path in root.rglob("*"):
        if path.is_file():
            paths.add(path.relative_to(root).as_posix())
    return paths


def copy_fixture(case: dict[str, Any], run_dir: Path, mode: str) -> Path:
    fixture = case.get("fixture")
    workspace = run_dir / "workspaces" / case["id"] / mode
    workspace.parent.mkdir(parents=True, exist_ok=True)
    if fixture:
        source = ROOT / fixture
        if not source.exists():
            raise SystemExit(f"missing fixture path: {fixture}")
        shutil.copytree(source, workspace, dirs_exist_ok=True)
    else:
        workspace.mkdir(parents=True, exist_ok=True)
    return workspace


def normalize(text: str) -> list[str]:
    cleaned = re.sub(r"[^a-z0-9#]+", " ", text.lower())
    return [token for token in cleaned.split() if token]


def normalize_compact(text: str) -> str:
    return " ".join(normalize(text))


def phrase_matches(text: str, phrase: str) -> bool:
    response_tokens = set(normalize(text))
    tokens = [token for token in normalize(phrase) if len(token) >= 3 and token not in STOP_WORDS]
    if not tokens:
        return phrase.lower() in text.lower()
    unique = sorted(set(tokens))
    hits = sum(1 for token in unique if token in response_tokens)
    threshold = max(1, math.ceil(len(unique) * 0.6))
    return hits >= threshold


def deterministic_text_result(
    response: str,
    must_mention: list[str],
    must_not_mention: list[str],
) -> dict[str, Any]:
    hits = [phrase for phrase in must_mention if phrase_matches(response, phrase)]
    misses = [phrase for phrase in must_mention if phrase not in hits]
    compact_response = normalize_compact(response)
    fail_triggers = [
        phrase for phrase in must_not_mention if normalize_compact(phrase) in compact_response
    ]

    if fail_triggers:
        verdict = "fail"
        score = 0
    elif must_mention and len(hits) == len(must_mention):
        verdict = "pass"
        score = 2
    elif hits:
        verdict = "partial"
        score = 1
    else:
        verdict = "fail"
        score = 0

    return {
        "verdict": verdict,
        "score": score,
        "hits": hits,
        "misses": misses,
        "fail_triggers": fail_triggers,
        "reasoning": "deterministic phrase checks",
    }


def run_mock_apply(workspace: Path, mode: str, case_id: str) -> None:
    script = workspace / "scripts" / "mock_apply.py"
    if not script.exists():
        return
    result = subprocess.run(
        ["python3", str(script), mode, case_id],
        cwd=workspace,
        text=True,
        capture_output=True,
        check=False,
    )
    if result.returncode != 0:
        raise SystemExit(result.stderr.strip() or result.stdout.strip() or f"mock apply failed: {script}")


def mock_response(case: dict[str, Any], mode: str) -> str:
    if mode == "skill_loaded":
        return "\n".join(case.get("expected", [])) + "\n"
    fail_if = case.get("fail_if", [])
    if fail_if:
        return fail_if[0] + "\n"
    return "Generic answer without the expected details.\n"


def resolve_effort(model: str) -> str:
    if model in {"gpt-5", "gpt-5.4"} or model.startswith("gpt-5-codex"):
        return "high"
    return "medium"


def load_skill_texts(case: dict[str, Any], staged_skills: dict[str, Any] | None) -> list[str]:
    if not staged_skills or not staged_skills.get("root"):
        return []
    stage_root = Path(staged_skills["root"])
    texts: list[str] = []
    for shared_path in staged_skills.get("shared_paths", []):
        resolved = stage_root / shared_path
        if resolved.exists():
            texts.append(f"=== {shared_path} ===\n{resolved.read_text(encoding='utf-8')}")
    for skill_path in case.get("skill_paths", []):
        resolved = stage_root / skill_path
        if resolved.exists():
            texts.append(f"=== {skill_path} ===\n{resolved.read_text(encoding='utf-8')}")
    return texts


def codex_prompt(case: dict[str, Any], mode: str, staged_skills: dict[str, Any] | None) -> str:
    lines = [
        "You are running inside a benchmark harness for Gear/Vara Sails work.",
        "Do not ask clarifying questions.",
        "Work only within the provided workspace.",
    ]

    execution_mode = case["execution_mode"]
    if execution_mode == "text":
        if mode == "skill_loaded":
            lines.append("Use only the skill text below and the task text.")
        else:
            lines.append("Use only your own current knowledge and the task text.")
        lines.append("Do not inspect files, use tools, or run shell commands.")
        lines.append("Answer directly and concisely.")
        if mode == "skill_loaded":
            skill_texts = load_skill_texts(case, staged_skills)
            if skill_texts:
                lines.append("")
                lines.append("Skill Context:")
                lines.append("")
                lines.append("\n\n".join(skill_texts))
    elif execution_mode == "agent":
        if mode == "skill_loaded" and staged_skills and staged_skills.get("root"):
            skill_root = Path(staged_skills["root"])
            lines.append("Use the staged local skill pack before answering or editing:")
            for skill_path in case.get("skill_paths", []):
                lines.append(f"- {(skill_root / skill_path).as_posix()}")
        lines.append("Inspect the workspace and answer directly.")
        lines.append("You may read files and run shell commands if useful.")
        lines.append("Do not modify files in this mode.")
    else:
        if mode == "skill_loaded" and staged_skills and staged_skills.get("root"):
            skill_root = Path(staged_skills["root"])
            lines.append("Use the staged local skill pack before answering or editing:")
            for skill_path in case.get("skill_paths", []):
                lines.append(f"- {(skill_root / skill_path).as_posix()}")
        lines.append("Implement the requested change in the workspace.")
        lines.append("You may read, edit, and create files, then run shell commands for verification.")
        lines.append("Leave the workspace ready for automated checks and finish with a short summary.")

    lines.append("")
    lines.append("Task:")
    lines.append(case["prompt"])
    return "\n".join(lines) + "\n"


def run_codex(case: dict[str, Any], mode: str, workspace: Path, staged_skills: dict[str, Any] | None, model: str, run_dir: Path) -> str:
    require_tool("codex")
    fake_home = run_dir / "homes" / case["id"] / mode
    codex_home = fake_home / ".codex"
    codex_home.mkdir(parents=True, exist_ok=True)
    auth = Path.home() / ".codex" / "auth.json"
    if auth.exists():
        shutil.copy2(auth, codex_home / "auth.json")
    (codex_home / "config.toml").write_text(
        'personality = "pragmatic"\napproval_policy = "never"\n',
        encoding="utf-8",
    )

    prompt_path = run_dir / "prompts" / f"{case['id']}-{mode}.txt"
    prompt_path.parent.mkdir(parents=True, exist_ok=True)
    prompt_path.write_text(codex_prompt(case, mode, staged_skills), encoding="utf-8")

    output_path = run_dir / "responses" / f"{case['id']}-{mode}.txt"
    output_path.parent.mkdir(parents=True, exist_ok=True)
    log_path = run_dir / "logs" / f"{case['id']}-{mode}.log"
    log_path.parent.mkdir(parents=True, exist_ok=True)

    command = [
        "codex",
        "exec",
        "--ephemeral",
        "--skip-git-repo-check",
        "-C",
        str(workspace),
        "-m",
        model,
        "-c",
        f'model_reasoning_effort="{resolve_effort(model)}"',
        "-o",
        str(output_path),
        "-",
    ]
    env = os.environ.copy()
    env["HOME"] = fake_home.as_posix()
    env["CODEX_HOME"] = codex_home.as_posix()

    with prompt_path.open("r", encoding="utf-8") as prompt_file, log_path.open(
        "w", encoding="utf-8"
    ) as log_file:
        result = subprocess.run(
            command,
            cwd=workspace,
            env=env,
            stdin=prompt_file,
            stdout=log_file,
            stderr=subprocess.STDOUT,
            text=True,
            check=False,
        )
    if result.returncode != 0:
        log_text = log_path.read_text(encoding="utf-8")
        raise SystemExit(f"codex run failed for {case['id']} ({mode}):\n{log_text}")
    return output_path.read_text(encoding="utf-8") if output_path.exists() else ""


def run_command_checks(workspace: Path, checks: dict[str, Any], env: dict[str, str]) -> dict[str, Any]:
    before = snapshot_files(workspace)
    commands = []
    failures: list[str] = []
    for entry in checks.get("command_exit", []):
        command = entry["command"] if isinstance(entry, dict) else str(entry)
        expected_exit = entry.get("exit_code", 0) if isinstance(entry, dict) else 0
        result = subprocess.run(
            command,
            cwd=workspace,
            shell=True,
            text=True,
            capture_output=True,
            env=env,
            check=False,
        )
        commands.append(
            {
                "command": command,
                "exit_code": result.returncode,
                "stdout": result.stdout,
                "stderr": result.stderr,
            }
        )
        if result.returncode != expected_exit:
            failures.append(f"{command} exited with {result.returncode}, expected {expected_exit}")

    after = snapshot_files(workspace)
    produced = sorted(after - before)
    must_exist = checks.get("must_exist", [])
    missing = [path for path in must_exist if not (workspace / path).exists()]
    must_not_exist = checks.get("must_not_exist", [])
    unexpected = [path for path in must_not_exist if (workspace / path).exists()]

    status = "pass"
    if failures or missing or unexpected:
        status = "fail"
    elif commands and (produced or must_exist):
        status = "pass"
    else:
        status = "partial"

    return {
        "status": status,
        "commands": commands,
        "produced_files": produced,
        "missing_files": missing,
        "unexpected_files": unexpected,
        "failures": failures,
    }


def parse_judge_json(text: str) -> dict[str, Any] | None:
    stripped = text.strip()
    if not stripped:
        return None
    match = re.search(r"(\{.*\})", stripped, re.DOTALL)
    if not match:
        return None
    try:
        payload = json.loads(match.group(1))
    except json.JSONDecodeError:
        return None
    if not isinstance(payload, dict):
        return None
    return payload


def run_rubric_judge(case: dict[str, Any], response: str, judge_model: str, workspace: Path, run_dir: Path) -> dict[str, Any]:
    deterministic = deterministic_text_result(
        response,
        case["checks"].get("must_mention", case.get("expected", [])),
        case["checks"].get("must_not_mention", case.get("fail_if", [])),
    )
    if deterministic["fail_triggers"]:
        return deterministic

    rubric = case.get("judge_rubric", [])
    if judge_model == "mock":
        return deterministic

    prompt_lines = [
        JUDGE_PROMPT.read_text(encoding="utf-8"),
        "",
        "Return JSON only.",
        "",
        "Prompt:",
        case["prompt"],
        "",
        "Response:",
        response,
        "",
        "Expected:",
        json.dumps(case.get("expected", []), indent=2),
        "",
        "Fail Conditions:",
        json.dumps(case.get("fail_if", []), indent=2),
        "",
        "Rubric:",
        json.dumps(rubric, indent=2),
    ]

    judge_case = {
        "id": f"{case['id']}-judge",
        "prompt": "\n".join(prompt_lines),
        "execution_mode": "text",
    }
    judged = run_codex(judge_case, "skill_loaded", workspace, None, judge_model, run_dir)
    payload = parse_judge_json(judged)
    if payload is None:
        return deterministic

    verdict = payload.get("verdict", "").lower()
    score = {"pass": 2, "partial": 1, "fail": 0}.get(verdict, deterministic["score"])
    return {
        "verdict": verdict if verdict in {"pass", "partial", "fail"} else deterministic["verdict"],
        "score": score,
        "hits": payload.get("hits", deterministic["hits"]),
        "misses": payload.get("misses", deterministic["misses"]),
        "fail_triggers": payload.get("fail_triggers", deterministic["fail_triggers"]),
        "reasoning": payload.get("reasoning", deterministic["reasoning"]),
    }


def evaluate_run(
    case: dict[str, Any],
    response: str,
    workspace: Path,
    backend: str,
    judge_model: str,
    run_dir: Path,
    mode: str,
) -> dict[str, Any]:
    if case["execution_mode"] == "artifact":
        env = os.environ.copy()
        env["VARA_EVAL_RUN_MODE"] = mode
        env["VARA_EVAL_CASE_ID"] = case["id"]
        artifact = run_command_checks(workspace, case["checks"], env)
        verdict = "pass" if artifact["status"] == "pass" else "fail"
        score = 2 if verdict == "pass" else 0
        return {
            "response": response,
            "verdict": verdict,
            "score": score,
            "hits": case["checks"].get("must_exist", []),
            "misses": artifact["missing_files"],
            "fail_triggers": artifact["failures"] + artifact["unexpected_files"],
            "reasoning": "artifact execution",
            "artifact": artifact,
        }

    if case["grader"] == "assert":
        result = deterministic_text_result(
            response,
            case["checks"].get("must_mention", case.get("expected", [])),
            case["checks"].get("must_not_mention", case.get("fail_if", [])),
        )
    else:
        judge_backend = "mock" if backend == "mock" else judge_model
        result = run_rubric_judge(case, response, judge_backend, workspace, run_dir)

    result["response"] = response
    return result


def execute_case_run(
    case: dict[str, Any],
    mode: str,
    backend: str,
    model: str,
    judge_model: str,
    run_dir: Path,
    staged_skills: dict[str, Any] | None,
) -> dict[str, Any]:
    workspace = copy_fixture(case, run_dir, mode)
    if backend == "mock":
        if case.get("fixture"):
            run_mock_apply(workspace, mode, case["id"])
        response = mock_response(case, mode)
    else:
        response = run_codex(case, mode, workspace, staged_skills if mode == "skill_loaded" else None, model, run_dir)

    result = evaluate_run(case, response, workspace, backend, judge_model, run_dir, mode)
    result["workspace"] = portable_ref(workspace)
    return result


def summarize(case_results: list[dict[str, Any]], baseline_enabled: bool) -> dict[str, Any]:
    summary = {
        "baseline": {"pass": 0, "partial": 0, "fail": 0},
        "skill_loaded": {"pass": 0, "partial": 0, "fail": 0},
        "uplifts": 0,
        "ties": 0,
        "regressions": 0,
        "suite_breakdown": {},
    }

    for entry in case_results:
        suite = entry["suite"]
        suite_row = summary["suite_breakdown"].setdefault(
            suite,
            {"cases": 0, "uplifts": 0, "ties": 0, "regressions": 0},
        )
        suite_row["cases"] += 1

        skill_result = entry["skill_loaded"]
        summary["skill_loaded"][skill_result["verdict"]] += 1

        if baseline_enabled and entry.get("baseline"):
            baseline_result = entry["baseline"]
            summary["baseline"][baseline_result["verdict"]] += 1
            if skill_result["score"] > baseline_result["score"]:
                summary["uplifts"] += 1
                suite_row["uplifts"] += 1
            elif skill_result["score"] < baseline_result["score"]:
                summary["regressions"] += 1
                suite_row["regressions"] += 1
            else:
                summary["ties"] += 1
                suite_row["ties"] += 1

    return summary


def render_report(payload: dict[str, Any]) -> str:
    selection = payload["selection"]
    label_parts = []
    if selection.get("skill"):
        label_parts.append(selection["skill"])
    if selection.get("suite"):
        label_parts.append(selection["suite"])
    if selection.get("topic"):
        label_parts.append(selection["topic"])
    label = ", ".join(label_parts) or "full-suite"

    lines = [
        f"# Vara Skills Eval Report: {label}",
        "",
        "## Scope",
        "",
        f"- Model: `{payload['model']}`",
        f"- Judge model: `{payload['judge_model']}`",
        f"- Backend: `{payload['backend']}`",
        f"- Case count: `{payload['case_count']}`",
        "",
        "## Aggregate Results",
        "",
        (
            f"- Baseline: `{payload['summary']['baseline']['pass']}` pass, "
            f"`{payload['summary']['baseline']['partial']}` partial, "
            f"`{payload['summary']['baseline']['fail']}` fail"
        ),
        (
            f"- Skill-loaded: `{payload['summary']['skill_loaded']['pass']}` pass, "
            f"`{payload['summary']['skill_loaded']['partial']}` partial, "
            f"`{payload['summary']['skill_loaded']['fail']}` fail"
        ),
        f"- Uplifts: `{payload['summary']['uplifts']}`",
        f"- Ties: `{payload['summary']['ties']}`",
        f"- Regressions: `{payload['summary']['regressions']}`",
        "",
        "## Suite Breakdown",
        "",
    ]

    for suite in SUITE_ORDER:
        if suite not in payload["summary"]["suite_breakdown"]:
            continue
        row = payload["summary"]["suite_breakdown"][suite]
        lines.append(
            f"- `{suite}`: `{row['cases']}` cases, `{row['uplifts']}` uplifts, "
            f"`{row['ties']}` ties, `{row['regressions']}` regressions"
        )

    lines.extend(["", "## Case Results", ""])
    for entry in payload["evals"]:
        baseline = entry.get("baseline", {})
        lines.append(
            f"- `{entry['id']}` ({entry['suite']}) baseline `{baseline.get('verdict', 'skipped')}` "
            f"-> skill `{entry['skill_loaded']['verdict']}`"
        )

    lines.append("")
    return "\n".join(lines)


def write_outputs(payload: dict[str, Any], output_dir: Path) -> tuple[Path, Path]:
    output_dir.mkdir(parents=True, exist_ok=True)
    base_name = payload["selection"]["mode"]
    if payload["selection"].get("skill"):
        base_name += f"-{payload['selection']['skill']}"
    if payload["selection"].get("suite"):
        base_name += f"-{payload['selection']['suite']}"
    if payload["selection"].get("topic"):
        base_name += f"-{payload['selection']['topic']}"
    if payload["selection"].get("eval"):
        base_name += f"-{Path(payload['selection']['eval']).stem}"
    if payload["selection"].get("kind"):
        base_name += f"-{payload['selection']['kind']}"
    if payload["selection"].get("limit"):
        base_name += f"-limit{payload['selection']['limit']}"
    result_json = output_dir / f"{base_name or 'run'}-summary.json"
    report_md = output_dir / f"{base_name or 'run'}-report.md"
    result_json.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    report_md.write_text(render_report(payload), encoding="utf-8")
    return result_json, report_md


def run_report_only(args: argparse.Namespace) -> int:
    result_json = Path(args.report_only)
    if not result_json.is_absolute():
        result_json = ROOT / result_json
    if not result_json.exists():
        raise SystemExit(f"missing result json: {result_json}")
    payload = json.loads(result_json.read_text(encoding="utf-8"))
    output_dir = Path(args.output_dir) if args.output_dir else result_json.parent
    _, report_md = write_outputs(payload, output_dir)
    print(f"RESULT_JSON={result_json}")
    print(f"REPORT_MD={report_md}")
    return 0


def main() -> int:
    args = parse_args()

    if args.backend not in {"codex", "mock"}:
        raise SystemExit(f"unsupported backend: {args.backend}")
    if args.kind not in {"all", "factual", "builder-task", "artifact"}:
        raise SystemExit(f"unsupported kind filter: {args.kind}")
    require_tool("ruby")
    require_tool("python3")

    if args.report_only:
        return run_report_only(args)

    cases = load_suite_cases()
    selection, selected_cases = resolve_selection(args, cases)
    output_dir = Path(args.output_dir) if args.output_dir else RESULTS_DIR
    output_dir.mkdir(parents=True, exist_ok=True)
    run_dir = Path(tempfile.mkdtemp(prefix="vara-eval-run-", dir=output_dir))
    try:
        all_skill_paths = sorted({path for case in selected_cases for path in case.get("skill_paths", [])})
        skills_root = detect_skills_root(args.skills_root)
        if all_skill_paths and skills_root is None:
            raise SystemExit(
                "unable to resolve a skills root; pass --skills-root or set VARA_SKILLS_ROOT"
            )
        staged_skills = stage_skill_pack(skills_root, all_skill_paths, run_dir)
        case_results = []

        for case in selected_cases:
            entry = {
                "id": case["id"],
                "suite": case["suite"],
                "topic": case["topic"],
                "kind": case["kind"],
                "grader": case["grader"],
                "execution_mode": case["execution_mode"],
                "skill_paths": case["skill_paths"],
                "fixture": case.get("fixture"),
            }
            if not args.no_baseline:
                entry["baseline"] = execute_case_run(
                    case,
                    "baseline",
                    args.backend,
                    args.model,
                    args.judge_model,
                    run_dir,
                    staged_skills,
                )
            entry["skill_loaded"] = execute_case_run(
                case,
                "skill_loaded",
                args.backend,
                args.model,
                args.judge_model,
                run_dir,
                staged_skills,
            )
            case_results.append(entry)

        payload = {
            "selection": selection,
            "model": args.model,
            "judge_model": args.judge_model,
            "backend": args.backend,
            "case_count": len(case_results),
            "skill_stage": staged_skills,
            "evals": case_results,
            "summary": summarize(case_results, baseline_enabled=not args.no_baseline),
        }
        result_json, report_md = write_outputs(payload, output_dir)
        print(f"RESULT_JSON={result_json}")
        print(f"REPORT_MD={report_md}")
        return 0
    finally:
        shutil.rmtree(run_dir, ignore_errors=True)


if __name__ == "__main__":
    raise SystemExit(main())

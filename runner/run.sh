#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ROOT="$(cd "${SCRIPT_DIR}/.." && pwd)"
RESULTS_DIR="${ROOT}/results"

usage() {
  cat <<'EOF'
Usage: run.sh (--skill <name> | --eval <path>) [options]

Minimal A/B runner for vara-skills-evals.

Options:
  --skill <name>         Use legacy evals/<name>.yaml
  --eval <path>          Use an explicit eval file
  --model <id>           Model id for response generation (default: gpt-5.4)
  --backend <name>       codex or mock (default: codex)
  --kind <name>          all, factual, builder-task, or artifact (default: all)
  --limit <n>            Limit the number of eval entries after filtering
  --output-dir <path>    Directory for JSON and Markdown outputs
  --skills-root <path>   Override the sibling skill-pack root used to resolve skills/ refs
  --no-baseline          Skip the baseline pass and score only skill-loaded answers
  --help, -h             Show this help
EOF
}

require_tool() {
  local tool="$1"
  if ! command -v "${tool}" >/dev/null 2>&1; then
    echo "missing required tool: ${tool}" >&2
    exit 1
  fi
}

resolve_effort() {
  local model="$1"
  case "${model}" in
    gpt-5|gpt-5.4|gpt-5-codex*)
      printf 'high\n'
      ;;
    *)
      printf 'medium\n'
      ;;
  esac
}

resolve_eval_path() {
  if [[ -n "${EVAL_PATH}" ]]; then
    printf '%s\n' "${EVAL_PATH}"
    return
  fi
  printf '%s/evals/%s.yaml\n' "${ROOT}" "${SKILL}"
}

run_codex_prompt() {
  local model="$1"
  local prompt_file="$2"
  local output_file="$3"
  local log_file="$4"
  local effort
  effort="$(resolve_effort "${model}")"

  CODEX_HOME="${CODEX_HOME_DIR}" codex exec \
    --ephemeral \
    --skip-git-repo-check \
    -C "${WORKSPACE_DIR}" \
    -m "${model}" \
    -c "model_reasoning_effort=\"${effort}\"" \
    -o "${output_file}" \
    - < "${prompt_file}" > "${log_file}" 2>&1
}

write_mock_response() {
  local mode="$1"
  local expected_json="$2"
  local fail_json="$3"
  local output_file="$4"

  python3 - "$mode" "$expected_json" "$fail_json" "$output_file" <<'PY'
from __future__ import annotations

import json
import sys
from pathlib import Path

mode = sys.argv[1]
expected = json.loads(sys.argv[2])
fail_if = json.loads(sys.argv[3])
output_file = Path(sys.argv[4])

if mode == "skill":
    lines = expected or ["Use the skill-specific guidance."]
else:
    lines = fail_if[:1] or ["Generic answer without the expected details."]

output_file.write_text("\n".join(lines) + "\n", encoding="utf-8")
PY
}

score_response() {
  local expected_json="$1"
  local fail_json="$2"
  local response_file="$3"
  local score_file="$4"

  python3 - "$expected_json" "$fail_json" "$response_file" "$score_file" <<'PY'
from __future__ import annotations

import json
import math
import re
import sys
from pathlib import Path

expected = json.loads(sys.argv[1])
fail_if = json.loads(sys.argv[2])
response_file = Path(sys.argv[3])
score_file = Path(sys.argv[4])
response_text = response_file.read_text(encoding="utf-8")

STOP = {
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
    "stay",
    "that",
    "the",
    "their",
    "them",
    "this",
    "to",
    "use",
    "with",
}


def normalize(text: str) -> list[str]:
    cleaned = re.sub(r"[^a-z0-9#]+", " ", text.lower())
    return [token for token in cleaned.split() if token]


response_tokens = normalize(response_text)
response_set = set(response_tokens)


def phrase_matches(phrase: str) -> bool:
    tokens = [token for token in normalize(phrase) if len(token) >= 3 and token not in STOP]
    if not tokens:
        return phrase.lower() in response_text.lower()
    unique = sorted(set(tokens))
    hits = sum(1 for token in unique if token in response_set)
    threshold = max(1, math.ceil(len(unique) * 0.6))
    return hits >= threshold


facts_matched = [phrase for phrase in expected if phrase_matches(phrase)]


def fail_phrase_matches(phrase: str) -> bool:
    lowered_response = response_text.lower()
    lowered_phrase = phrase.lower()
    if lowered_phrase in lowered_response:
        return True

    tokens = [token for token in normalize(phrase) if len(token) >= 3 and token not in STOP]
    if not tokens:
        return False
    unique = sorted(set(tokens))
    return all(token in response_set for token in unique)


fails_matched = [phrase for phrase in fail_if if fail_phrase_matches(phrase)]

status = "fail"
score = 0
if not fails_matched:
    if expected and len(facts_matched) == len(expected):
        status = "pass"
        score = 2
    elif facts_matched:
        status = "partial"
        score = 1

payload = {
    "status": status,
    "score": score,
    "facts_matched": facts_matched,
    "fails_matched": fails_matched,
}
score_file.write_text(json.dumps(payload, indent=2), encoding="utf-8")
PY
}

build_prompt_files() {
  local prompt_text="$1"
  local skill_text="$2"
  local eval_id="$3"
  local work_dir="$4"
  local base_prompt_file="${work_dir}/${eval_id}-baseline.prompt.txt"
  local skill_prompt_file="${work_dir}/${eval_id}-skill.prompt.txt"

  cat > "${base_prompt_file}" <<EOF
Answer the following Vara/Gear Sails builder task directly and concisely.
Do not read files, inspect the filesystem, or run shell commands.
Use only your current knowledge and the task text.

Task:
${prompt_text}
EOF

  cat > "${skill_prompt_file}" <<EOF
Use the following skill guidance as authoritative context for this Vara/Gear Sails builder task.
Do not read files, inspect the filesystem, or run shell commands.
Use only the skill text below and the task text.

Skill:
${skill_text}

Task:
${prompt_text}
EOF

  printf '%s\n%s\n' "${base_prompt_file}" "${skill_prompt_file}"
}

evaluate_artifact_contract() {
  local artifact_json="$1"
  local output_file="$2"

  python3 - "$artifact_json" "$ROOT" "$output_file" <<'PY'
from __future__ import annotations

import json
import sys
from pathlib import Path

artifact = json.loads(sys.argv[1])
root = Path(sys.argv[2])
output_file = Path(sys.argv[3])

fixture_dir = root / artifact["fixture_dir"]
contract = root / artifact["contract"]
contract_ready = fixture_dir.exists() and contract.exists()

payload = {
    "status": "not-run",
    "mode": artifact.get("mode", "unknown"),
    "fixture_dir": artifact["fixture_dir"],
    "contract": artifact["contract"],
    "contract_ready": contract_ready,
    "expected_outputs": artifact.get("expected_outputs", []),
    "reason": "artifact execution scaffold pending",
}
output_file.write_text(json.dumps(payload, indent=2), encoding="utf-8")
PY
}

require_tool ruby
require_tool python3

SKILL=""
EVAL_PATH=""
MODEL="gpt-5.4"
BACKEND="codex"
KIND="all"
LIMIT=0
OUTPUT_DIR="${RESULTS_DIR}"
SKILLS_ROOT=""
NO_BASELINE=0

while [[ $# -gt 0 ]]; do
  case "$1" in
    --help|-h)
      usage
      exit 0
      ;;
    --skill)
      SKILL="${2:-}"
      shift 2
      ;;
    --eval)
      EVAL_PATH="${2:-}"
      shift 2
      ;;
    --model)
      MODEL="${2:-}"
      shift 2
      ;;
    --backend)
      BACKEND="${2:-}"
      shift 2
      ;;
    --kind)
      KIND="${2:-}"
      shift 2
      ;;
    --limit)
      LIMIT="${2:-}"
      shift 2
      ;;
    --output-dir)
      OUTPUT_DIR="${2:-}"
      shift 2
      ;;
    --skills-root)
      SKILLS_ROOT="${2:-}"
      shift 2
      ;;
    --no-baseline)
      NO_BASELINE=1
      shift
      ;;
    *)
      echo "unknown argument: $1" >&2
      usage >&2
      exit 1
      ;;
  esac
done

if [[ -z "${SKILL}" && -z "${EVAL_PATH}" ]]; then
  echo "either --skill or --eval is required" >&2
  exit 1
fi

if [[ -n "${SKILL}" && -n "${EVAL_PATH}" ]]; then
  echo "use only one of --skill or --eval" >&2
  exit 1
fi

if [[ "${BACKEND}" != "codex" && "${BACKEND}" != "mock" ]]; then
  echo "unsupported backend: ${BACKEND}" >&2
  exit 1
fi

if [[ "${KIND}" != "all" && "${KIND}" != "factual" && "${KIND}" != "builder-task" && "${KIND}" != "artifact" ]]; then
  echo "unsupported kind filter: ${KIND}" >&2
  exit 1
fi

if [[ "${BACKEND}" == "codex" ]]; then
  require_tool codex
fi

EVAL_FILE="$(resolve_eval_path)"
if [[ ! -f "${EVAL_FILE}" ]]; then
  echo "missing eval file: ${EVAL_FILE}" >&2
  exit 1
fi

mkdir -p "${OUTPUT_DIR}"
RUN_STAMP="$(date '+%F-%H%M%S')"
RUN_DIR="$(mktemp -d "${OUTPUT_DIR}/tmp.${RUN_STAMP}.XXXXXX")"
trap 'rm -rf "${RUN_DIR}"' EXIT

if [[ "${BACKEND}" == "codex" ]]; then
  CODEX_HOME_DIR="${RUN_DIR}/codex-home"
  WORKSPACE_DIR="${RUN_DIR}/workspace"
  mkdir -p "${CODEX_HOME_DIR}/skills"
  mkdir -p "${WORKSPACE_DIR}"
  cp "${HOME}/.codex/auth.json" "${CODEX_HOME_DIR}/auth.json"
  cat > "${CODEX_HOME_DIR}/config.toml" <<'EOF'
personality = "pragmatic"
approval_policy = "never"
EOF
fi

EVAL_JSON="$(ruby -ryaml -rjson -e 'puts JSON.dump(YAML.load_file(ARGV[0]))' "${EVAL_FILE}")"

NORMALIZED_JSON="$(python3 - "$EVAL_JSON" "$EVAL_FILE" "$KIND" "$LIMIT" "$SKILLS_ROOT" "$ROOT" <<'PY'
from __future__ import annotations

import json
import os
import sys
from pathlib import Path

data = json.loads(sys.argv[1])
eval_file = sys.argv[2]
kind_filter = sys.argv[3]
limit = int(sys.argv[4])
skills_root = sys.argv[5]
root = Path(sys.argv[6])


def detect_skills_root() -> Path | None:
    env_root = os.environ.get("VARA_SKILLS_ROOT", "")
    if skills_root:
        return Path(skills_root)
    if env_root:
        return Path(env_root)

    for candidate in (root.parent / "gear-agent-skills", root.parent / "vara-skills"):
        if (candidate / "skills").is_dir():
            return candidate
    return None


def portable_eval_ref(raw: str) -> str:
    path = Path(raw)
    if not path.is_absolute():
        return path.as_posix()
    try:
        return path.relative_to(root).as_posix()
    except ValueError:
        return path.as_posix()


def portable_skill_ref(raw: str) -> str:
    path = Path(raw)
    if not path.is_absolute():
        return path.as_posix()

    parts = path.parts
    if "skills" in parts:
        idx = parts.index("skills")
        return Path(*parts[idx:]).as_posix()
    return path.as_posix()


resolved_skills_root = detect_skills_root()


def resolve_skill_path(ref: str) -> str:
    path = Path(ref)
    if path.is_absolute():
        return path.as_posix()
    if ref.startswith("skills/") and resolved_skills_root is not None:
        return (resolved_skills_root / ref).as_posix()
    return (root / path).as_posix()


if isinstance(data, dict) and "evals" in data:
    label = data["skill"]
    skill_paths = [portable_skill_ref(data["skill_path"])]
    rows = [
        {
            "id": entry["id"],
            "suite": "legacy",
            "topic": data["skill"],
            "kind": entry["kind"],
            "grader": "assert",
            "prompt": entry["prompt"],
            "expected": entry["expected_facts"],
            "fail_if": entry["fail_if"],
            "artifact_checks": None,
        }
        for entry in data["evals"]
    ]
else:
    label = data["id"]
    skill_paths = [portable_skill_ref(path) for path in data["skill_paths"]]
    rows = [
        {
            "id": data["id"],
            "suite": data["suite"],
            "topic": data["topic"],
            "kind": data["kind"],
            "grader": data["grader"],
            "prompt": data["prompt"],
            "expected": data["expected"],
            "fail_if": data["fail_if"],
            "artifact_checks": data.get("artifact_checks"),
        }
    ]

if kind_filter != "all":
    rows = [row for row in rows if row["kind"] == kind_filter]
if limit > 0:
    rows = rows[:limit]

payload = {
    "label": label,
    "eval_file": portable_eval_ref(eval_file),
    "skill_paths": skill_paths,
    "resolved_skill_paths": [resolve_skill_path(path) for path in skill_paths],
    "rows": rows,
}
print(json.dumps(payload))
PY
)"

LABEL="$(python3 - "$NORMALIZED_JSON" <<'PY'
import json
import sys
print(json.loads(sys.argv[1])["label"])
PY
)"

PRIMARY_SKILL_PATH="$(python3 - "$NORMALIZED_JSON" <<'PY'
import json
import sys
paths = json.loads(sys.argv[1])["skill_paths"]
print(paths[0] if paths else "")
PY
)"

SKILL_TEXT="$(python3 - "$NORMALIZED_JSON" "$BACKEND" <<'PY'
from __future__ import annotations

import json
import sys
from pathlib import Path

normalized = json.loads(sys.argv[1])
backend = sys.argv[2]
chunks: list[str] = []

for skill_ref, resolved_path in zip(normalized["skill_paths"], normalized["resolved_skill_paths"]):
    path = Path(resolved_path)
    if path.is_file():
        chunks.append(f"## {path.name}\n{path.read_text(encoding='utf-8')}")
    elif backend == "mock":
        chunks.append(f"## {Path(skill_ref).name}\n# mock skill content for {skill_ref}")
    else:
        raise SystemExit(f"missing skill file: {skill_ref} (resolved to {path})")

print("\n\n---\n\n".join(chunks))
PY
)"

python3 - "$NORMALIZED_JSON" "$RUN_DIR/selected-evals.json" <<'PY'
import json
import sys
from pathlib import Path

normalized = json.loads(sys.argv[1])
rows = normalized["rows"]
output_path = Path(sys.argv[2])
output_path.write_text(json.dumps(rows, indent=2), encoding="utf-8")
PY

if [[ ! -s "${RUN_DIR}/selected-evals.json" ]]; then
  echo "no eval entries selected for ${LABEL}" >&2
  exit 1
fi

EVAL_COUNT="$(python3 - "${RUN_DIR}/selected-evals.json" <<'PY'
import json
import sys
with open(sys.argv[1], "r", encoding="utf-8") as handle:
    print(len(json.load(handle)))
PY
)"

if [[ "${EVAL_COUNT}" == "0" ]]; then
  echo "no eval entries selected for ${LABEL}" >&2
  exit 1
fi

RESULT_JSON_PATH="${OUTPUT_DIR}/${RUN_STAMP}-${LABEL}-${MODEL}.json"
REPORT_MD_PATH="${OUTPUT_DIR}/${RUN_STAMP}-${LABEL}-${MODEL}.md"

while IFS= read -r eval_row; do
  eval_id="$(python3 - "$eval_row" <<'PY'
import json
import sys
print(json.loads(sys.argv[1])["id"])
PY
)"
  suite_value="$(python3 - "$eval_row" <<'PY'
import json
import sys
print(json.loads(sys.argv[1])["suite"])
PY
)"
  topic_value="$(python3 - "$eval_row" <<'PY'
import json
import sys
print(json.loads(sys.argv[1])["topic"])
PY
)"
  prompt_text="$(python3 - "$eval_row" <<'PY'
import json
import sys
print(json.loads(sys.argv[1])["prompt"])
PY
)"
  kind_value="$(python3 - "$eval_row" <<'PY'
import json
import sys
print(json.loads(sys.argv[1])["kind"])
PY
)"
  grader_value="$(python3 - "$eval_row" <<'PY'
import json
import sys
print(json.loads(sys.argv[1])["grader"])
PY
)"
  expected_json="$(python3 - "$eval_row" <<'PY'
import json
import sys
print(json.dumps(json.loads(sys.argv[1])["expected"]))
PY
)"
  fail_json="$(python3 - "$eval_row" <<'PY'
import json
import sys
print(json.dumps(json.loads(sys.argv[1])["fail_if"]))
PY
)"
  artifact_json="$(python3 - "$eval_row" <<'PY'
import json
import sys
print(json.dumps(json.loads(sys.argv[1])["artifact_checks"]))
PY
)"

  mapfile -t prompt_files < <(build_prompt_files "${prompt_text}" "${SKILL_TEXT}" "${eval_id}" "${RUN_DIR}")
  baseline_prompt_file="${prompt_files[0]}"
  skill_prompt_file="${prompt_files[1]}"

  baseline_response_file="${RUN_DIR}/${eval_id}-baseline.response.txt"
  baseline_score_file="${RUN_DIR}/${eval_id}-baseline.score.json"
  skill_response_file="${RUN_DIR}/${eval_id}-skill.response.txt"
  skill_score_file="${RUN_DIR}/${eval_id}-skill.score.json"
  artifact_score_file="${RUN_DIR}/${eval_id}-artifact.json"

  if [[ "${NO_BASELINE}" == "0" ]]; then
    if [[ "${BACKEND}" == "mock" ]]; then
      write_mock_response "baseline" "${expected_json}" "${fail_json}" "${baseline_response_file}"
      : > "${RUN_DIR}/${eval_id}-baseline.log"
    else
      run_codex_prompt "${MODEL}" "${baseline_prompt_file}" "${baseline_response_file}" "${RUN_DIR}/${eval_id}-baseline.log"
    fi
    score_response "${expected_json}" "${fail_json}" "${baseline_response_file}" "${baseline_score_file}"
  fi

  if [[ "${BACKEND}" == "mock" ]]; then
    write_mock_response "skill" "${expected_json}" "${fail_json}" "${skill_response_file}"
    : > "${RUN_DIR}/${eval_id}-skill.log"
  else
    run_codex_prompt "${MODEL}" "${skill_prompt_file}" "${skill_response_file}" "${RUN_DIR}/${eval_id}-skill.log"
  fi
  score_response "${expected_json}" "${fail_json}" "${skill_response_file}" "${skill_score_file}"

  if [[ "${grader_value}" == "artifact" && "${artifact_json}" != "null" ]]; then
    evaluate_artifact_contract "${artifact_json}" "${artifact_score_file}"
  fi

  python3 - "$RUN_DIR/results.jsonl" "$eval_id" "$suite_value" "$topic_value" "$kind_value" "$grader_value" "$prompt_text" "$expected_json" "$fail_json" "$baseline_response_file" "$baseline_score_file" "$skill_response_file" "$skill_score_file" "$artifact_score_file" "$NO_BASELINE" <<'PY'
from __future__ import annotations

import json
import sys
from pathlib import Path

results_path = Path(sys.argv[1])
eval_id = sys.argv[2]
suite_value = sys.argv[3]
topic_value = sys.argv[4]
kind_value = sys.argv[5]
grader_value = sys.argv[6]
prompt_text = sys.argv[7]
expected = json.loads(sys.argv[8])
fail_if = json.loads(sys.argv[9])
baseline_response_path = Path(sys.argv[10])
baseline_score_path = Path(sys.argv[11])
skill_response_path = Path(sys.argv[12])
skill_score_path = Path(sys.argv[13])
artifact_score_path = Path(sys.argv[14])
no_baseline = sys.argv[15] == "1"

payload = {
    "id": eval_id,
    "suite": suite_value,
    "topic": topic_value,
    "kind": kind_value,
    "grader": grader_value,
    "prompt": prompt_text,
    "expected": expected,
    "fail_if": fail_if,
    "skill_loaded": {
        "response": skill_response_path.read_text(encoding="utf-8").strip(),
        "score": json.loads(skill_score_path.read_text(encoding="utf-8")),
    },
}

if not no_baseline:
    payload["baseline"] = {
        "response": baseline_response_path.read_text(encoding="utf-8").strip(),
        "score": json.loads(baseline_score_path.read_text(encoding="utf-8")),
    }

if artifact_score_path.exists():
    payload["artifact"] = json.loads(artifact_score_path.read_text(encoding="utf-8"))

with results_path.open("a", encoding="utf-8") as handle:
    handle.write(json.dumps(payload) + "\n")
PY
done < <(python3 - "${RUN_DIR}/selected-evals.json" <<'PY'
import json
import sys
for entry in json.load(open(sys.argv[1], "r", encoding="utf-8")):
    print(json.dumps(entry))
PY
)

python3 - "$RUN_DIR/results.jsonl" "$LABEL" "$MODEL" "$BACKEND" "$EVAL_FILE" "$PRIMARY_SKILL_PATH" "$NORMALIZED_JSON" "$NO_BASELINE" "$RESULT_JSON_PATH" <<'PY'
from __future__ import annotations

import json
import sys
from pathlib import Path

results_jsonl = Path(sys.argv[1])
label = sys.argv[2]
model = sys.argv[3]
backend = sys.argv[4]
eval_file = sys.argv[5]
primary_skill_path = sys.argv[6]
normalized = json.loads(sys.argv[7])
no_baseline = sys.argv[8] == "1"
output_path = Path(sys.argv[9])

rows = [json.loads(line) for line in results_jsonl.read_text(encoding="utf-8").splitlines() if line.strip()]
eval_file = normalized["eval_file"]

summary = {
    "baseline_pass": 0,
    "baseline_partial": 0,
    "baseline_fail": 0,
    "skill_loaded_pass": 0,
    "skill_loaded_partial": 0,
    "skill_loaded_fail": 0,
    "uplift_count": 0,
    "regression_count": 0,
    "artifact_not_run": 0,
}

for row in rows:
    skill_score = row["skill_loaded"]["score"]
    summary[f"skill_loaded_{skill_score['status']}"] += 1
    if not no_baseline and "baseline" in row:
        baseline_score = row["baseline"]["score"]
        summary[f"baseline_{baseline_score['status']}"] += 1
        if skill_score["score"] > baseline_score["score"]:
            summary["uplift_count"] += 1
        elif skill_score["score"] < baseline_score["score"]:
            summary["regression_count"] += 1
    if row.get("artifact", {}).get("status") == "not-run":
        summary["artifact_not_run"] += 1

payload = {
    "skill": label,
    "model": model,
    "backend": backend,
    "eval_file": eval_file,
    "skill_path": primary_skill_path,
    "skill_paths": normalized["skill_paths"],
    "evals": rows,
    "summary": summary,
}
output_path.write_text(json.dumps(payload, indent=2), encoding="utf-8")
PY

python3 - "$RESULT_JSON_PATH" "$REPORT_MD_PATH" <<'PY'
from __future__ import annotations

import json
import sys
from pathlib import Path

result_path = Path(sys.argv[1])
report_path = Path(sys.argv[2])
data = json.loads(result_path.read_text(encoding="utf-8"))
summary = data["summary"]

lines = [
    f"# Eval Report: {data['skill']} ({data['model']})",
    "",
    f"- Backend: `{data['backend']}`",
    f"- Eval file: `{data['eval_file']}`",
    f"- Primary skill file: `{data['skill_path']}`",
    "",
    "## Summary",
    "",
    f"- Baseline: {summary['baseline_pass']} pass, {summary['baseline_partial']} partial, {summary['baseline_fail']} fail",
    f"- Skill-loaded: {summary['skill_loaded_pass']} pass, {summary['skill_loaded_partial']} partial, {summary['skill_loaded_fail']} fail",
    f"- Uplifts: {summary['uplift_count']}",
    f"- Regressions: {summary['regression_count']}",
    f"- Artifact checks not run: {summary['artifact_not_run']}",
    "",
    "## Eval Rows",
    "",
]

for row in data["evals"]:
    lines.append(f"### {row['id']} ({row['kind']})")
    lines.append("")
    lines.append(f"- Suite: {row['suite']}")
    lines.append(f"- Grader: {row['grader']}")
    lines.append(f"- Prompt: {row['prompt']}")
    if "baseline" in row:
        lines.append(f"- Baseline status: {row['baseline']['score']['status']}")
    lines.append(f"- Skill-loaded status: {row['skill_loaded']['score']['status']}")
    if "artifact" in row:
        lines.append(f"- Artifact status: {row['artifact']['status']}")
    lines.append("")

report_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
PY

printf 'RESULT_JSON=%s\n' "${RESULT_JSON_PATH}"
printf 'REPORT_MD=%s\n' "${REPORT_MD_PATH}"

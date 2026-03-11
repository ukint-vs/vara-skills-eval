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
  --skill <name>         Use evals/<name>.yaml
  --eval <path>          Use an explicit eval file
  --model <id>           Model id for response generation (default: gpt-5.4)
  --backend <name>       codex or mock (default: codex)
  --kind <name>          all, factual, or builder-task (default: all)
  --limit <n>            Limit the number of eval entries after filtering
  --output-dir <path>    Directory for JSON and Markdown outputs
  --skills-root <path>   Override the canonical vara-skills repo root in skill_path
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

if [[ "${KIND}" != "all" && "${KIND}" != "factual" && "${KIND}" != "builder-task" ]]; then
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

SKILL_NAME="$(python3 - "$EVAL_JSON" <<'PY'
import json
import sys
data = json.loads(sys.argv[1])
print(data["skill"])
PY
)"

SKILL_PATH="$(python3 - "$EVAL_JSON" "$SKILLS_ROOT" <<'PY'
import json
import sys
from pathlib import Path

data = json.loads(sys.argv[1])
skills_root = sys.argv[2]
skill_path = Path(data["skill_path"])
if skills_root:
    repo_root = Path("/Users/ukintvs/Documents/projects/gear-agent-skills")
    try:
        relative = skill_path.relative_to(repo_root)
    except ValueError:
        relative = skill_path.name
    skill_path = Path(skills_root) / relative
print(skill_path)
PY
)"

if [[ -f "${SKILL_PATH}" ]]; then
  SKILL_TEXT="$(cat "${SKILL_PATH}")"
elif [[ "${BACKEND}" == "mock" ]]; then
  SKILL_TEXT="# mock skill content for ${SKILL_NAME}"
else
  echo "missing skill file: ${SKILL_PATH}" >&2
  exit 1
fi

RESULT_JSON_PATH="${OUTPUT_DIR}/${RUN_STAMP}-${SKILL_NAME}-${MODEL}.json"
REPORT_MD_PATH="${OUTPUT_DIR}/${RUN_STAMP}-${SKILL_NAME}-${MODEL}.md"

python3 - "$EVAL_JSON" "$KIND" "$LIMIT" "$RUN_DIR/selected-evals.json" <<'PY'
from __future__ import annotations

import json
import sys
from pathlib import Path

data = json.loads(sys.argv[1])
kind = sys.argv[2]
limit = int(sys.argv[3])
output_path = Path(sys.argv[4])
evals = data["evals"]
if kind != "all":
    evals = [entry for entry in evals if entry["kind"] == kind]
if limit > 0:
    evals = evals[:limit]
output_path.write_text(json.dumps(evals, indent=2), encoding="utf-8")
PY

if [[ ! -s "${RUN_DIR}/selected-evals.json" ]]; then
  echo "no eval entries selected for ${SKILL_NAME}" >&2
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
  echo "no eval entries selected for ${SKILL_NAME}" >&2
  exit 1
fi

while IFS= read -r eval_row; do
  eval_id="$(python3 - "$eval_row" <<'PY'
import json
import sys
print(json.loads(sys.argv[1])["id"])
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
  expected_json="$(python3 - "$eval_row" <<'PY'
import json
import sys
print(json.dumps(json.loads(sys.argv[1])["expected_facts"]))
PY
)"
  fail_json="$(python3 - "$eval_row" <<'PY'
import json
import sys
print(json.dumps(json.loads(sys.argv[1])["fail_if"]))
PY
)"

  mapfile -t prompt_files < <(build_prompt_files "${prompt_text}" "${SKILL_TEXT}" "${eval_id}" "${RUN_DIR}")
  baseline_prompt_file="${prompt_files[0]}"
  skill_prompt_file="${prompt_files[1]}"

  baseline_response_file="${RUN_DIR}/${eval_id}-baseline.response.txt"
  baseline_score_file="${RUN_DIR}/${eval_id}-baseline.score.json"
  skill_response_file="${RUN_DIR}/${eval_id}-skill.response.txt"
  skill_score_file="${RUN_DIR}/${eval_id}-skill.score.json"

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

  python3 - "$RUN_DIR/results.jsonl" "$eval_id" "$kind_value" "$prompt_text" "$expected_json" "$fail_json" "$baseline_response_file" "$baseline_score_file" "$skill_response_file" "$skill_score_file" "$NO_BASELINE" <<'PY'
from __future__ import annotations

import json
import sys
from pathlib import Path

results_path = Path(sys.argv[1])
eval_id = sys.argv[2]
kind_value = sys.argv[3]
prompt_text = sys.argv[4]
expected = json.loads(sys.argv[5])
fail_if = json.loads(sys.argv[6])
baseline_response_path = Path(sys.argv[7])
baseline_score_path = Path(sys.argv[8])
skill_response_path = Path(sys.argv[9])
skill_score_path = Path(sys.argv[10])
no_baseline = sys.argv[11] == "1"

payload = {
    "id": eval_id,
    "kind": kind_value,
    "prompt": prompt_text,
    "expected_facts": expected,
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

python3 - "$RUN_DIR/results.jsonl" "$SKILL_NAME" "$MODEL" "$BACKEND" "$EVAL_FILE" "$SKILL_PATH" "$NO_BASELINE" "$RESULT_JSON_PATH" <<'PY'
from __future__ import annotations

import json
import sys
from pathlib import Path

results_jsonl = Path(sys.argv[1])
skill = sys.argv[2]
model = sys.argv[3]
backend = sys.argv[4]
eval_file = sys.argv[5]
skill_path = sys.argv[6]
no_baseline = sys.argv[7] == "1"
output_path = Path(sys.argv[8])

rows = [json.loads(line) for line in results_jsonl.read_text(encoding="utf-8").splitlines() if line.strip()]

summary = {
    "baseline_pass": 0,
    "baseline_partial": 0,
    "baseline_fail": 0,
    "skill_loaded_pass": 0,
    "skill_loaded_partial": 0,
    "skill_loaded_fail": 0,
    "uplift_count": 0,
    "regression_count": 0,
}

for row in rows:
    skill_score = row["skill_loaded"]["score"]
    summary[f"skill_loaded_{skill_score['status']}"] += 1
    if not no_baseline:
        baseline_score = row["baseline"]["score"]
        summary[f"baseline_{baseline_score['status']}"] += 1
        if skill_score["score"] > baseline_score["score"]:
            summary["uplift_count"] += 1
        elif skill_score["score"] < baseline_score["score"]:
            summary["regression_count"] += 1

payload = {
    "skill": skill,
    "model": model,
    "backend": backend,
    "eval_file": eval_file,
    "skill_path": skill_path,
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
    f"- Skill file: `{data['skill_path']}`",
    "",
    "## Summary",
    "",
]

if "baseline_pass" in summary:
    lines.extend(
        [
            f"- Baseline: {summary['baseline_pass']} pass, {summary['baseline_partial']} partial, {summary['baseline_fail']} fail",
            f"- Skill-loaded: {summary['skill_loaded_pass']} pass, {summary['skill_loaded_partial']} partial, {summary['skill_loaded_fail']} fail",
            f"- Uplifts: {summary['uplift_count']}",
            f"- Regressions: {summary['regression_count']}",
        ]
    )
else:
    lines.append(f"- Skill-loaded: {summary['skill_loaded_pass']} pass, {summary['skill_loaded_partial']} partial, {summary['skill_loaded_fail']} fail")

lines.extend(["", "## Eval Rows", ""])

for row in data["evals"]:
    lines.append(f"### {row['id']} ({row['kind']})")
    lines.append("")
    lines.append(f"- Prompt: {row['prompt']}")
    if "baseline" in row:
      lines.append(f"- Baseline status: {row['baseline']['score']['status']}")
    lines.append(f"- Skill-loaded status: {row['skill_loaded']['score']['status']}")
    lines.append("")

report_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
PY

printf 'RESULT_JSON=%s\n' "${RESULT_JSON_PATH}"
printf 'REPORT_MD=%s\n' "${REPORT_MD_PATH}"

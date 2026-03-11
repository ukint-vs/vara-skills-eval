#!/usr/bin/env bash
set -euo pipefail

usage() {
  cat <<'EOF'
Usage: run.sh [--skill <name>] [--model <id>] [--no-baseline]

Minimal runner scaffold for vara-skills-evals.
EOF
}

SKILL=""
MODEL=""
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
    --model)
      MODEL="${2:-}"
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

printf 'SKILL=%s\n' "${SKILL}"
printf 'MODEL=%s\n' "${MODEL}"
printf 'NO_BASELINE=%s\n' "${NO_BASELINE}"

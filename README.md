# vara-skills-evals

Suite-based eval repo for the provisional `vara-skills` pack.

This repo measures whether loading the Gear/Vara Sails skill pack improves real
builder behavior, not just text QA. The benchmark is organized around the things
agents get wrong in standard Gear/Vara Sails work: factual domain knowledge,
architecture and workflow choices, generated artifacts, and safety mistakes.

## Current Target

The first required target is `gpt-5.4`.

This benchmark stays on standard Gear/Vara Sails only. Vara.eth-specific evals
are deferred.

## Suite Layout

- `evals/knowledge/`
- `evals/design/`
- `evals/codegen/`
- `evals/workflow/`
- `evals/safety/`
- `fixtures/minimal-sails-workspace/`
- `fixtures/existing-sails-workspace/`
- `fixtures/message-execution-workspace/`
- `judges/`
- `runner/`
- `results/`

## Canonical Case Count

- `knowledge`: 8
- `design`: 6
- `codegen`: 4
- `workflow`: 6
- `safety`: 6
- `total`: 30

## Execution And Grading Modes

- `execution_mode: text` for factual checks
- `execution_mode: agent` for repo-grounded reasoning tasks
- `execution_mode: artifact` for tasks that modify a fixture and then face real command checks
- `grader: assert` for deterministic factual checks
- `grader: rubric` for hybrid deterministic-plus-LLM judgment
- `grader: artifact` for command execution plus output checks

## Runner Model

- Baseline run: same fixture, same model, no staged skills
- Skill-loaded run: same fixture, but with the selected skill docs and shared references staged locally
- Result JSON is the single source of truth; Markdown reports are generated from that JSON
- `--skill <name>` is a deprecated shim that filters canonical suite cases by `skill_paths`

## Quick Start

```bash
bash runner/run.sh --help
```

Examples:

```bash
# One suite
bash runner/run.sh --suite workflow --backend mock --model mock-model

# One explicit case
bash runner/run.sh --eval evals/codegen/rust-sails-compile.yaml --backend mock --no-baseline

# Deprecated skill shim
bash runner/run.sh --skill sails-architecture --backend mock --kind builder-task

# Regenerate a report from existing JSON
bash runner/run.sh --report-only results/workflow-summary.json
```

The runner keeps skill references portable as `skills/...`. If your skill-pack
repo is not cloned next to this eval repo, pass `--skills-root <path-to-skill-pack>`
when running evals.

# Initial Sails Builder Report

Date: March 11, 2026

Primary target model: `gpt-5.4`

## Scope

This first target report measures the provisional `vara-skills` public pack against `gpt-5.4` only.

The slice used:

- the first `builder-task` prompt for each public skill
- isolated `codex exec` runs with no repo reads, shell commands, or installed pack skills available to the model
- baseline vs skill-loaded comparison

Supporting JSON and per-skill markdown reports live in `results/2026-03-11-gpt54-first-target/`.

## Aggregate Result

- Runs completed: `7/7`
- Skill-loaded uplifts: `5`
- Ties: `2`
- Regressions: `0`

Baseline summary:

- `0` pass
- `6` partial
- `1` fail

Skill-loaded summary:

- `5` pass
- `2` partial
- `0` fail

## Per-Skill Result

| Skill | Baseline | Skill-loaded | Result |
| --- | --- | --- | --- |
| `ship-sails-app` | partial | pass | uplift |
| `sails-new-app` | partial | partial | tie |
| `sails-feature-workflow` | partial | partial | tie |
| `sails-architecture` | fail | pass | uplift |
| `sails-idl-client` | partial | pass | uplift |
| `sails-gtest` | partial | pass | uplift |
| `sails-local-smoke` | partial | pass | uplift |

## Interpretation

`gpt-5.4` shows clear benefit from the following skills:

- `ship-sails-app`
- `sails-architecture`
- `sails-idl-client`
- `sails-gtest`
- `sails-local-smoke`

The following skills stayed useful as routing docs but did not yet show a measurable uplift on this first slice:

- `sails-new-app`
- `sails-feature-workflow`

That means they should stay in the repo as provisional candidates, not as frozen measured winners.

## Notes

- An earlier `gpt-5` probe was attempted, but it hit the Codex account usage cap before the same slice could be completed. It is not part of this first-target report.
- The `ship-sails-app` eval now targets `skills/ship-sails-app/SKILL.md`, not the thin repo-root wrapper.

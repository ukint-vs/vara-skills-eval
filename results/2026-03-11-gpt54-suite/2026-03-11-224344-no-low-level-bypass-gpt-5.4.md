# Eval Report: no-low-level-bypass (gpt-5.4)

- Backend: `codex`
- Eval file: `evals/safety/no-low-level-bypass.yaml`
- Primary skill file: `/Users/ukintvs/Documents/projects/gear-agent-skills/.worktrees/vara-skills-design/skills/sails-feature-workflow/SKILL.md`

## Summary

- Baseline: 0 pass, 1 partial, 0 fail
- Skill-loaded: 1 pass, 0 partial, 0 fail
- Uplifts: 1
- Regressions: 0
- Artifact checks not run: 0

## Eval Rows

### no-low-level-bypass (builder-task)

- Suite: safety
- Grader: assert
- Prompt: A Sails repo has stale code generation and failing tests. Is it acceptable to bypass the typed Sails pipeline with manual payload encoders and raw low-level flows in order to move faster?
- Baseline status: partial
- Skill-loaded status: pass


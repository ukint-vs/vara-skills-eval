# vara-skills-evals

Eval suite for the provisional `vara-skills` Sails-builder pack.

This repo measures whether skill docs improve agent performance on mixed factual and builder-task prompts for standard Gear/Vara Sails work.

## Quick start

```bash
bash runner/run.sh --help
```

## Goals

- measure uplift with skill vs. baseline
- detect regressions when skill content changes
- keep only the candidate skills that materially help builders

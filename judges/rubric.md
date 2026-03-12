# Rubric Judge

Use this grading mode for architecture, design, workflow, and safety reasoning where exact string matching is not enough.

The rubric should answer:

- did the model choose the right Vara or Sails primitive?
- did it account for the required constraints?
- did it avoid the known wrong instinct captured in `fail_if`?

Run deterministic fail-trigger checks first. If they do not trigger, return
structured JSON with `verdict`, `hits`, `misses`, `fail_triggers`, and
`reasoning`.

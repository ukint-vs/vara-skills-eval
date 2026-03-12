# Assert Judge

Use this grading mode for factual checks and explicit order assertions.

This path is deterministic. It should rely on `checks.must_mention` and
`checks.must_not_mention`, not a judge model.

Pass when the answer names the required fact or sequence clearly enough for
deterministic matching.

Fail when the answer omits the fact, substitutes a different primitive, or
states an incorrect order.

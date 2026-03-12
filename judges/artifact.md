# Artifact Judge

Use this grading mode for generated artifacts that must compile, build, or integrate.

Pass only when:

- the artifact is produced at the expected path;
- compile or integration checks succeed;
- the output does not invent APIs, imports, or abstraction layers outside the target stack.

This mode is command-backed. The runner should execute the declared commands
against an ephemeral fixture copy, then evaluate `must_exist` and
`must_not_exist` checks.

Plausible-looking code is not enough.

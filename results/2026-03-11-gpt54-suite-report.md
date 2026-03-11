# 2026-03-11 gpt-5.4 Milestone-One Suite Report

## Scope

- Target model: `gpt-5.4`
- Taxonomy: `knowledge`, `codegen`, `workflow`, `safety`
- Case count: `12`
- Result directory: `results/2026-03-11-gpt54-suite/`

## Aggregate Results

- Baseline: `0` pass, `9` partial, `3` fail
- Skill-loaded: `2` pass, `9` partial, `1` fail
- Uplifts: `4`
- Ties: `8`
- Regressions: `0`
- Artifact checks not run: `2`

## Measured Winners

- `sails-default-path`: moved from partial to pass
- `gas-reservation`: moved from fail to partial
- `no-low-level-bypass`: moved from partial to pass
- `js-client-from-idl`: moved from fail to partial on textual checks
  - Artifact execution is still `not-run`; this is not yet a compile-backed win

## Ties

- `rust-sails-compile`
  - Stayed partial; artifact execution still `not-run`
- `address-format-ss58`
- `delayed-messages`
- `idl-client-path`
- `voucher-signless`
  - Stayed fail with and without skills
- `waitlist-rent`
- `no-key-address-hallucination`
- `sails-feature-flow`

## Suite Breakdown

- `knowledge`: `7` cases, `2` uplifts, `5` ties, `0` regressions
- `codegen`: `2` cases, `1` textual uplift, `1` tie, `0` regressions
- `workflow`: `1` case, `0` uplifts, `1` tie, `0` regressions
- `safety`: `2` cases, `1` uplift, `1` tie, `0` regressions

## Notes

- The current codegen artifact path is scaffolded but not automated. Both codegen cases recorded contract-ready fixtures and `not-run` artifact status.
- `voucher-signless` remains the clearest content gap in the current pack. The skill-loaded answer did not improve over baseline.
- The suite produced no regressions, so the current pack is directionally safe to refine against `gpt-5.4`.

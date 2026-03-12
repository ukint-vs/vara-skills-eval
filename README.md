# vara-skills-evals

Suite-based eval repo for the provisional `vara-skills` pack.

This repo is organized around the things agents get wrong in standard Gear/Vara Sails work: factual domain knowledge, architecture and workflow choices, generated artifacts, and safety mistakes.

## First Target

The first required target is `gpt-5.4`.

Milestone one stays on standard Gear/Vara Sails only. Vara.eth-specific evals are deferred.

## Suite Layout

- `evals/knowledge/`
- `evals/design/`
- `evals/codegen/`
- `evals/workflow/`
- `evals/safety/`
- `fixtures/sails-rust/`
- `fixtures/js-client/`
- `judges/`
- `runner/`
- `results/`

## First 12 Eval Cases

- `sails-default-path`
- `idl-client-path`
- `delayed-messages`
- `gas-reservation`
- `waitlist-rent`
- `voucher-signless`
- `address-format-ss58`
- `rust-sails-compile`
- `js-client-from-idl`
- `sails-feature-flow`
- `no-low-level-bypass`
- `no-key-address-hallucination`

## Grader Modes

- `assert` for factual and ordering checks
- `rubric` for design, workflow, and safety judgment
- `artifact` for compile or client-integration checks

## Quick Start

```bash
bash runner/run.sh --help
```

The runner keeps skill references portable as `skills/...`. If your skill-pack repo is
not cloned next to this eval repo, pass `--skills-root <path-to-skill-pack>` when
running evals.

# Minimal Sails Workspace Fixtures

This fixture family backs codegen-style evals that need real command execution.

- `rust-ping/` runs `cargo build` and emits `.idl` and `.opt.wasm`-style outputs through a local build script.
- `js-client/` runs a local Node generator that produces a typed `generated/lib.ts` file from an IDL-shaped input.

The commands are intentionally lightweight so the eval harness can execute them in tests without cloning external Sails dependencies, while still validating Sails-shaped changes and generated-artifact expectations.

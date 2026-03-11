# Sails Rust Fixture Contract

This fixture family defines artifact-backed checks for standard Gear/Vara Sails Rust
program generation.

## Purpose

- Verify that a generated answer stays on the Sails path.
- Catch fallback to raw `gstd` entry points when the task calls for Sails.
- Reserve space for compile-oriented checks in milestone one.

## Expected Inputs

- A prompt that asks for a minimal or focused Sails Rust change.
- An answer that uses `#[service]` and `#[program]`.
- A workspace that keeps the normal Sails build flow and IDL generation.

## Contract

- The artifact check is cargo-oriented.
- The generated workspace must preserve IDL generation.
- The generated workspace is expected to emit `.idl` and `.opt.wasm` artifacts.
- Raw `handle()` or `init()`-only scaffolds do not satisfy this fixture.

## Milestone-One Status

- This repo currently records the fixture contract and validates that the contract exists.
- Full compile execution can be added later behind this contract without changing eval case shape.

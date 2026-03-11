# JavaScript Client Fixture Contract

This fixture family defines artifact-backed checks for standard Vara Sails JavaScript
client-library generation and usage.

## Purpose

- Verify that a generated answer stays IDL-driven.
- Catch invented EVM or ABI patterns in standard Vara Sails client work.
- Keep the focus on `sails-js` as a client library, not a runtime target.

## Expected Inputs

- A prompt that asks for JavaScript or TypeScript interaction with a Sails program.
- An answer that uses the program IDL and a typed client path.
- A client integration that connects through Gear tooling instead of raw ABI hacks.

## Contract

- The artifact check is client-library oriented.
- The generated path must mention or produce a `sails-js`-based client flow.
- The fixture expects IDL-driven outputs such as a generated `lib.ts` or equivalent typed class surface.
- Answers that skip the IDL or replace it with Ethereum ABI assumptions do not satisfy this fixture.

## Milestone-One Status

- This repo currently records the fixture contract and validates that the contract exists.
- Full client-generation execution can be added later behind this contract without changing eval case shape.

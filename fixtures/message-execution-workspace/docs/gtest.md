# Gtest Notes

- Queue execution is block-driven, not automatic at send time.
- Tests should advance blocks explicitly and may use `BlockRunMode` when timing matters.
- Production-style tests re-read state after async boundaries and assert replies or events.

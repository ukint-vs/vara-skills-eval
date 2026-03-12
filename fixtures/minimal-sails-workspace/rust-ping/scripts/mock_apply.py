#!/usr/bin/env python3

from __future__ import annotations

from pathlib import Path
import sys


ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "src" / "lib.rs"
PASS_SNIPPET = '''pub const SAILS_SNIPPET: &str = r#"
#[service]
impl PingService {
    #[export]
    pub fn ping(&self) -> &'static str {
        "pong"
    }
}

#[program]
impl Program {
    pub fn ping(&self) -> PingService {
        PingService
    }
}
"#;

pub fn fixture_ready() -> bool {
    true
}
'''


def main() -> int:
    mode = sys.argv[1]
    if mode == "skill_loaded":
        SOURCE.write_text(PASS_SNIPPET, encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

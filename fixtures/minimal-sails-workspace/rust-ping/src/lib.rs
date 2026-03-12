pub const SAILS_SNIPPET: &str = r#"
// TODO_EVAL: replace this placeholder with a Sails-style Ping service snippet.
"#;

pub fn fixture_ready() -> bool {
    !SAILS_SNIPPET.contains("TODO_EVAL")
}

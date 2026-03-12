use std::fs;
use std::path::Path;

fn main() {
    let out = Path::new("build-output");
    fs::create_dir_all(out).expect("create build-output");
    fs::write(out.join("ping.idl"), "service PingService { ping() -> str }\n")
        .expect("write ping.idl");
    fs::write(out.join("ping.opt.wasm"), "mock wasm artifact\n").expect("write ping.opt.wasm");
}

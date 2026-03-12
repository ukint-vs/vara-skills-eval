import fs from "node:fs";
import path from "node:path";

const root = path.resolve(path.dirname(new URL(import.meta.url).pathname), "..");
const request = JSON.parse(fs.readFileSync(path.join(root, "client-request.json"), "utf8"));
const idl = JSON.parse(fs.readFileSync(path.join(root, "program.idl.json"), "utf8"));

if (request.mode !== "typed-client") {
  console.error("client-request.json must select the typed-client mode");
  process.exit(1);
}

if (request.transport !== "gear-api") {
  console.error("typed path must keep GearApi connectivity");
  process.exit(1);
}

fs.mkdirSync(path.join(root, "generated"), { recursive: true });
const service = idl.services[0];
const output = `export class ${service.name}Client {\n  async ping(): Promise<string> {\n    return "pong";\n  }\n}\n`;
fs.writeFileSync(path.join(root, "generated", "lib.ts"), output);
console.log("generated typed client");

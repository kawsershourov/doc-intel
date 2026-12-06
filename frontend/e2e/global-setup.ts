import { execFileSync } from "node:child_process";
import path from "node:path";

export const FIXTURE_DIR = path.join(__dirname, ".fixtures");

export default function globalSetup() {
  const backend = path.join(__dirname, "..", "..", "backend");
  execFileSync(path.join(backend, ".venv", "bin", "python"), [path.join(__dirname, "make_fixtures.py"), FIXTURE_DIR],
    { cwd: backend, stdio: "inherit", env: { ...process.env, PYTHONPATH: backend } });
}

// freerest — check: test albo lint (backend pytest/ruff, frontend vitest/tsc).
import { spawnSync } from "node:child_process";
import { fileURLToPath } from "node:url";
import path from "node:path";

const root = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "..");
const PY = path.join(root, "backend", ".venv", "Scripts", "python.exe");
const mode = process.argv[2];

function run(cmd, args, cwd) {
  console.log(`> ${cmd} ${args.join(" ")}`);
  const r = spawnSync(cmd, args, { cwd, stdio: "inherit", shell: true });
  if (r.status !== 0) process.exit(r.status ?? 1);
}

if (mode === "test") {
  run(PY, ["-m", "pytest"], path.join(root, "backend"));
  run("npm.cmd", ["run", "test"], path.join(root, "frontend"));
} else if (mode === "lint") {
  run(PY, ["-m", "ruff", "check", "."], path.join(root, "backend"));
  run(PY, ["-m", "ruff", "format", "--check", "."], path.join(root, "backend"));
  run("npm.cmd", ["run", "typecheck"], path.join(root, "frontend"));
  run("npm.cmd", ["run", "lint"], path.join(root, "frontend"));
  run("node", ["scripts/version.mjs", "check"], root);
} else {
  console.error("Użycie: node scripts/check.mjs test|lint");
  process.exit(2);
}

// freerest — setup: venv backend + npm install frontend.
import { spawnSync } from "node:child_process";
import { fileURLToPath } from "node:url";
import path from "node:path";

const root = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "..");
const PY = path.join(root, "backend", ".venv", "Scripts", "python.exe");

function run(cmd, args, cwd) {
  console.log(`> ${cmd} ${args.join(" ")}`);
  const r = spawnSync(cmd, args, { cwd, stdio: "inherit" });
  if (r.status !== 0) process.exit(r.status ?? 1);
}

run("python", ["-m", "venv", ".venv"], path.join(root, "backend"));
run(PY, ["-m", "pip", "install", "-e", ".[dev]"], path.join(root, "backend"));
run(process.platform === "win32" ? "npm.cmd" : "npm", ["install"], path.join(root, "frontend"));
console.log("Setup gotowy. Uruchom: npm run dev");

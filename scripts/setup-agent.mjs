// freerest — osobne środowisko Pythona dla silnika agenta OpenHands (backend/.venv-openhands).
import { spawnSync } from "node:child_process";
import { fileURLToPath } from "node:url";
import path from "node:path";

const backend = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "..", "backend");
const bin = process.platform === "win32" ? ["Scripts", "python.exe"] : ["bin", "python"];
const MAIN = path.join(backend, ".venv", ...bin);
const AGENT = path.join(backend, ".venv-openhands", ...bin);

function run(cmd, args) {
  console.log(`> ${cmd} ${args.join(" ")}`);
  const r = spawnSync(cmd, args, { cwd: backend, stdio: "inherit" });
  if (r.status !== 0) process.exit(r.status ?? 1);
}

run(MAIN, ["-m", "venv", ".venv-openhands"]);
run(AGENT, ["-m", "pip", "install", "-r", path.join("openhands_worker", "requirements.txt")]);
console.log("Silnik OpenHands gotowy. Wybierz go w Ustawieniach freeresta.");

// freerest — dev: API (uvicorn :8300) i/lub UI (vite :5190).
import { spawn, spawnSync } from "node:child_process";
import { fileURLToPath } from "node:url";
import path from "node:path";

const root = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "..");
const PY = path.join(root, "backend", ".venv", "Scripts", "python.exe");
const which = process.argv[2]; // "", "api" albo "web"

function spawnCmd(cmd, args, cwd, extra = {}) {
  const r = spawn(cmd, args, { cwd, stdio: "inherit", shell: true, ...extra });
  r.on("exit", (code) => {
    if (which) process.exit(code ?? 0);
  });
  return r;
}

const children = [];
if (which !== "web") {
  // Na Windows `--reload` restartuje proces roboczy, wysyłając CTRL_C_EVENT do całej konsoli — bez
  // osobnej (ukrytej) konsoli zabijał też Vite i sam `npm run dev`. Wyjście dalej trafia do tego terminala.
  const isolated = process.platform === "win32" ? { detached: true, windowsHide: true, shell: false } : {};
  children.push(
    spawnCmd(PY, ["-m", "uvicorn", "app.main:app", "--host", process.env.FREEREST_BIND_HOST || "0.0.0.0", "--port", "8300", "--reload", "--reload-dir", "app", "--reload-dir", "modules", "--timeout-graceful-shutdown", "3"],
      path.join(root, "backend"), isolated),
  );
}
if (which !== "api") {
  children.push(spawnCmd("npm.cmd", ["run", "dev"], path.join(root, "frontend")));
}
process.on("SIGINT", () => {
  for (const c of children) spawnSync("taskkill", ["/pid", String(c.pid), "/T", "/F"], { shell: true });
  process.exit(0);
});
console.log("API: http://localhost:8300, UI: http://localhost:5190");

// freerest: wersja z liczby commitów (backend/app/versions.json). Co 10 commitów rośnie trzecia liczba, co 100 druga,
// co 1000 pierwsza (commit 0 = 0.0.1, 10 = 0.0.2, 100 = 0.1.1, 1000 = 1.0.1).
//   node scripts/version.mjs            pokaż bieżącą wersję i stan
//   node scripts/version.mjs check      czy próg bieżącego (lub następnego) commita ma wpis i czy pliki są aktualne
//   node scripts/version.mjs stamp --pl "co się zmieniło" --en "what changed"
//   node scripts/version.mjs sync       przepisz CHANGELOG.md i plakietkę w README.md z versions.json
//   node scripts/version.mjs current    sam numer wersji (dla CI)
//   node scripts/version.mjs notes      opis bieżącej wersji (dla CI)
import { spawnSync } from "node:child_process";
import { existsSync, readFileSync, writeFileSync } from "node:fs";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";

const root = join(dirname(fileURLToPath(import.meta.url)), "..");
const file = join(root, "backend", "app", "versions.json");
const changelog = join(root, "CHANGELOG.md");
const readme = join(root, "README.md");
const STEP = 10;
const BADGE = /(img\.shields\.io\/badge\/wersja-)\d+\.\d+\.\d+/;

const versionFor = (commits) => {
  const n = commits + STEP;
  return `${Math.floor(n / 1000)}.${Math.floor((n % 1000) / 100)}.${Math.floor((n % 100) / STEP)}`;
};

/** Próg, który obejmuje commit o numerze `next` (liczba commitów po jego wykonaniu). */
const milestone = (next) => Math.floor(next / STEP) * STEP;

const count = () =>
  Number.parseInt(spawnSync("git", ["rev-list", "--count", "HEAD"], { cwd: root, encoding: "utf8" }).stdout, 10);
const load = () => JSON.parse(readFileSync(file, "utf8"));
const read = (path) => (existsSync(path) ? readFileSync(path, "utf8").replaceAll("\r\n", "\n") : "");
const newestFirst = (data) => [...data.history].sort((a, b) => b.commits - a.commits);
const arg = (name) => {
  const i = process.argv.indexOf(`--${name}`);
  return i > 0 ? process.argv[i + 1] : undefined;
};

function renderChangelog(data) {
  const blocks = newestFirst(data).map((e) => `## ${versionFor(e.commits)} (${e.date})\n\n- ${e.pl}\n- EN: ${e.en}\n`);
  return [
    "# Historia zmian / Changelog\n",
    "Plik generowany z `backend/app/versions.json` (`node scripts/version.mjs`). Nie edytuj ręcznie.",
    "Szczegóły modułów są w ich plikach `CHANGELOG.md`.\n",
    blocks.join("\n"),
  ].join("\n");
}

const renderReadme = (data) => read(readme).replace(BADGE, `$1${versionFor(newestFirst(data)[0].commits)}`);

function sync(data) {
  writeFileSync(changelog, renderChangelog(data));
  writeFileSync(readme, renderReadme(data));
}

function main() {
  const mode = process.argv[2] ?? "show";
  const data = load();
  const have = new Set(data.history.map((e) => e.commits));
  const latest = newestFirst(data)[0];
  if (mode === "current") {
    console.log(versionFor(latest.commits));
    return 0;
  }
  if (mode === "notes") {
    console.log(`${latest.pl}\n\nEN: ${latest.en}`);
    return 0;
  }
  if (mode === "sync") {
    sync(data);
    return 0;
  }
  const done = count();
  // commit, który właśnie powstaje, ma numer done + 1
  const needed = milestone(done + 1);
  if (mode === "show") {
    console.log(`Wersja ${versionFor(latest.commits)} (próg ${latest.commits}), commitów w historii: ${done}.`);
    console.log(have.has(needed) ? "Wpis dla bieżącego progu jest." : `Brakuje wpisu dla progu ${needed} (${versionFor(needed)}).`);
    return 0;
  }
  if (mode === "check") {
    for (let m = 0; m <= needed; m += STEP) {
      if (!have.has(m)) {
        console.error(`Brak wpisu w backend/app/versions.json dla progu ${m} (wersja ${versionFor(m)}). Dopisz: node scripts/version.mjs stamp --pl "..." --en "..."`);
        return 1;
      }
    }
    const bad = data.history.find((e) => !e.pl?.trim() || !e.en?.trim());
    if (bad) {
      console.error(`Wpis ${bad.commits} nie ma opisu po polsku i po angielsku.`);
      return 1;
    }
    if (read(changelog) !== renderChangelog(data) || read(readme) !== renderReadme(data)) {
      console.error("CHANGELOG.md albo plakietka w README.md są nieaktualne. Uruchom: node scripts/version.mjs sync");
      return 1;
    }
    console.log(`Wersja ${versionFor(latest.commits)}: wpisy, CHANGELOG.md i README.md aktualne.`);
    return 0;
  }
  if (mode === "stamp") {
    const pl = arg("pl")?.trim();
    const en = arg("en")?.trim();
    if (!pl || !en) {
      console.error('Podaj opis po polsku i angielsku: --pl "..." --en "..."');
      return 1;
    }
    if (have.has(needed)) {
      console.error(`Próg ${needed} (${versionFor(needed)}) ma już wpis.`);
      return 1;
    }
    data.history.push({ commits: needed, date: new Date().toISOString().slice(0, 10), pl, en });
    data.history.sort((a, b) => a.commits - b.commits);
    writeFileSync(file, `${JSON.stringify(data, null, 2)}\n`);
    sync(data);
    console.log(`Dopisano wersję ${versionFor(needed)} (próg ${needed}).`);
    return 0;
  }
  console.error("Użycie: version.mjs [show|check|stamp|sync|current|notes]");
  return 1;
}

process.exit(main());

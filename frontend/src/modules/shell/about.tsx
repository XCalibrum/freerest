/** Wersja aplikacji (`GET /api/about`): numer w menu i karta „O programie” w Ustawieniach. */

import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { api } from "../../shared/api";
import { t, useLang } from "../../shared/i18n";
import { cn } from "../../shared/cn";

type About = {
  version: string;
  history: { version: string; date: string; pl: string; en: string }[];
  provider: string;
  license: string;
  repository: string;
};

/** `null`, dopóki backend nie odpowie (albo gdy jest starszy niż UI i nie zna adresu). */
function useAbout(): About | null {
  const [about, setAbout] = useState<About | null>(null);
  useEffect(() => {
    void api<About | null>("/api/about")
      .then((d) => setAbout(typeof d?.version === "string" ? d : null))
      .catch(() => {});
  }, []);
  return about;
}

export function VersionTag(props: { compact: boolean }) {
  const about = useAbout();
  if (!about) return null;
  return (
    <Link
      to="/ustawienia"
      title={t("about.title")}
      className={cn(
        "mb-1.5 block text-center text-muted transition-colors hover:text-ink",
        props.compact ? "text-[10px]" : "text-xs",
      )}
    >
      {props.compact ? about.version : `v${about.version}`}
    </Link>
  );
}

export function AboutCard() {
  const about = useAbout();
  const lang = useLang();
  if (!about) return null;
  return (
    <section
      aria-labelledby="about-title"
      className="mt-4 space-y-2 rounded-xl border border-line bg-surface p-3 text-sm shadow-card"
    >
      <h2 id="about-title" className="font-semibold text-ink">
        {t("about.title")}
      </h2>
      <p className="text-ink">
        freerest {about.version}
      </p>
      <p className="text-muted">
        {t("about.provider")} {about.provider}. {t("about.license")} {about.license}.
      </p>
      <details>
        <summary className="cursor-pointer text-ink">{t("about.history")}</summary>
        <ul className="mt-2 space-y-1 text-muted">
          {about.history.map((e) => (
            <li key={e.version}>
              <span className="font-medium text-ink">{e.version}</span> ({e.date}): {lang === "pl" ? e.pl : e.en}
            </li>
          ))}
        </ul>
      </details>
      <a className="text-muted underline hover:text-ink" href={about.repository} target="_blank" rel="noreferrer">
        GitHub
      </a>
    </section>
  );
}

import type { Config } from "tailwindcss";

// Kolory jako zmienne CSS (src/index.css). Jasny motyw to paleta Google, ciemny jest głęboki „IDE”.
export default {
  content: ["./index.html", "./src/**/*.{ts,tsx}"],
  darkMode: "class",
  theme: {
    extend: {
      colors: {
        bg: "rgb(var(--c-bg) / <alpha-value>)",
        surface: "rgb(var(--c-surface) / <alpha-value>)",
        raised: "rgb(var(--c-raised) / <alpha-value>)",
        line: "rgb(var(--c-line) / <alpha-value>)",
        field: "rgb(var(--c-field) / <alpha-value>)",
        ink: "rgb(var(--c-ink) / <alpha-value>)",
        muted: "rgb(var(--c-muted) / <alpha-value>)",
        accent: "rgb(var(--c-accent) / <alpha-value>)",
        danger: "rgb(var(--c-danger) / <alpha-value>)",
        tint: {
          blue: "rgb(var(--c-tint-blue) / <alpha-value>)",
          green: "rgb(var(--c-tint-green) / <alpha-value>)",
          amber: "rgb(var(--c-tint-amber) / <alpha-value>)",
          violet: "rgb(var(--c-tint-violet) / <alpha-value>)",
          rose: "rgb(var(--c-tint-rose) / <alpha-value>)",
        },
        // tło całego kafelka foldera (stonowany odcień koloru z palety FOLDER_COLORS)
        fill: {
          blue: "rgb(var(--c-fill-blue) / <alpha-value>)",
          green: "rgb(var(--c-fill-green) / <alpha-value>)",
          amber: "rgb(var(--c-fill-amber) / <alpha-value>)",
          violet: "rgb(var(--c-fill-violet) / <alpha-value>)",
          rose: "rgb(var(--c-fill-rose) / <alpha-value>)",
        },
      },
      fontFamily: {
        sans: ["Inter", "Segoe UI", "system-ui", "-apple-system", "sans-serif"],
        mono: ["JetBrains Mono", "Cascadia Code", "Consolas", "monospace"],
      },
      boxShadow: {
        glow: "0 0 0 1px rgb(var(--c-accent) / 0.35), 0 0 18px rgb(var(--c-accent) / 0.18)",
        card: "0 1px 2px rgb(0 0 0 / 0.06), 0 1px 3px rgb(0 0 0 / 0.08)",
      },
      keyframes: {
        "fade-in": {
          from: { opacity: "0", transform: "translateY(4px)" },
          to: { opacity: "1" },
        },
      },
      animation: { "fade-in": "fade-in 160ms ease-out" },
    },
  },
  plugins: [],
} satisfies Config;


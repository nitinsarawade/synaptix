import type { Config } from "tailwindcss";

/**
 * Tailwind configuration for Synaptix — Premium Royal Silver Design System.
 *
 * Light Mode (Primary): Pearl White (#F4F5F7), Soft Silver (#E8EBF0), White (#FFFFFF),
 *   Platinum borders (#D9DDE4), Royal Navy structure (#17233D), Royal Blue accent (#34528A).
 * Dark Mode (Neutral Charcoal/Graphite): Background (#111317), Surface (#191D23),
 *   Elevated (#222730), Border (#343B46), Text (#F1F3F6 / #AAB2BE), Accent (#7895C8).
 */
const config: Config = {
  darkMode: "class",
  content: ["./src/**/*.{ts,tsx}"],
  theme: {
    extend: {
      fontFamily: {
        sans: [
          "Inter",
          "ui-sans-serif",
          "system-ui",
          "-apple-system",
          "Segoe UI",
          "Roboto",
          "Helvetica Neue",
          "Arial",
          "sans-serif",
        ],
        mono: [
          "JetBrains Mono",
          "ui-monospace",
          "SFMono-Regular",
          "Menlo",
          "Consolas",
          "monospace",
        ],
      },
      colors: {
        pearl: "#F4F5F7",
        platinum: "#D9DDE4",
        "soft-silver": "#E8EBF0",
        "royal-navy": "#17233D",
        "royal-blue": "#34528A",
        charcoal: "#252C38",
        "muted-grey": "#747D8B",
        canvas: "rgb(var(--bg-canvas) / <alpha-value>)",
        surface: "rgb(var(--bg-surface) / <alpha-value>)",
        "surface-elevated": "rgb(var(--bg-elevated) / <alpha-value>)",
        "border-subtle": "rgb(var(--border-subtle) / <alpha-value>)",
        "border-strong": "rgb(var(--border-strong) / <alpha-value>)",
        ink: "rgb(var(--text-primary) / <alpha-value>)",
        "ink-secondary": "rgb(var(--text-secondary) / <alpha-value>)",
        "ink-muted": "rgb(var(--text-muted) / <alpha-value>)",
        accent: "rgb(var(--accent-primary) / <alpha-value>)",
        "accent-ink": "rgb(var(--accent-ink) / <alpha-value>)",
        navy: "rgb(var(--brand-navy) / <alpha-value>)",
        "navy-ink": "rgb(var(--brand-navy-ink) / <alpha-value>)",
      },
      boxShadow: {
        card: "0 1px 2px 0 rgba(17, 19, 23, 0.05), 0 1px 3px 0 rgba(23, 35, 61, 0.04)",
        panel: "0 8px 24px -6px rgba(17, 19, 23, 0.10)",
      },
    },
  },
  plugins: [],
};

export default config;

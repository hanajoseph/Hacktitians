/** @type {import('tailwindcss').Config} */
export default {
  darkMode: "class",
  content: ["./index.html", "./src/**/*.{js,jsx}"],
  theme: {
    extend: {
      colors: {
        /* Strict 50:45:5 Theme Tokens: Deep Navy (#101B2D), Clean Off-White (#F7F8FA), Teal Cyan (#20B8C0) */
        canvas: "rgb(var(--mp-canvas) / <alpha-value>)",
        nav: "#101B2D",
        "nav-elevated": "#182740",
        surface: "rgb(var(--mp-surface) / <alpha-value>)",
        "surface-muted": "rgb(var(--mp-surface-muted) / <alpha-value>)",
        ink: "rgb(var(--mp-ink) / <alpha-value>)",
        "ink-muted": "rgb(var(--mp-ink-muted) / <alpha-value>)",
        line: "rgb(var(--mp-line) / <alpha-value>)",

        /* Teal Cyan Accent System (#20B8C0 — 5% limited interactive accent) */
        royal: "#1A99A0",
        electric: "#20B8C0",
        neon: "#20B8C0",
        ice: "rgb(var(--mp-teal-ink) / <alpha-value>)",
        forest: "#20B8C0",
        "forest-dark": "#1A99A0",
        sage: "rgb(var(--mp-sage) / <alpha-value>)",

        /* Accessible Status & Urgency Accents */
        terracotta: "#EF4444",
        "terracotta-soft": "rgb(var(--mp-red-soft) / <alpha-value>)",
        "terracotta-ink": "rgb(var(--mp-red-ink) / <alpha-value>)",
        gold: "#F59E0B",
        "gold-soft": "rgb(var(--mp-gold-soft) / <alpha-value>)",
        "gold-ink": "rgb(var(--mp-gold-ink) / <alpha-value>)",
        "priority-green": "#22C55E",
        "priority-green-soft": "rgb(var(--mp-green-soft) / <alpha-value>)",
        "priority-green-ink": "rgb(var(--mp-green-ink) / <alpha-value>)",
      },
      fontFamily: {
        sans: [
          "Inter",
          "ui-sans-serif",
          "system-ui",
          "-apple-system",
          "BlinkMacSystemFont",
          '"Segoe UI"',
          "Roboto",
          "sans-serif",
        ],
      },
    },
  },
  plugins: [],
};

/** @type {import('tailwindcss').Config} */
export default {
  content: ["./index.html", "./src/**/*.{js,jsx}"],
  theme: {
    extend: {
      colors: {
        /* Midnight Electric Command Centre Palette */
        canvas: "#030916",
        nav: "#07152B",
        surface: "#0D2342",
        "surface-muted": "#122D54",
        ink: "#F4F8FF",
        "ink-muted": "#94A9C4",
        royal: "#1265D8",
        electric: "#168BFF",
        neon: "#32B5FF",
        ice: "#8BCBFF",
        line: "#1B3B6B",

        /* Semantic aliases preserving component API while matching Midnight Electric */
        forest: "#1265D8",
        "forest-dark": "#168BFF",
        sage: "#102E56",

        /* Strict Ticket Priority & Operational Status Accents */
        terracotta: "#EF4444",
        "terracotta-soft": "#2B1220",
        "terracotta-ink": "#EF4444",
        gold: "#FACC15",
        "gold-soft": "#2A2414",
        "gold-ink": "#FACC15",
        "priority-green": "#22C55E",
        "priority-green-soft": "#0B2922",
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

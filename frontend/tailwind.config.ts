import type { Config } from "tailwindcss";

const token = (name: string) => `rgb(var(--${name}) / <alpha-value>)`;

const config: Config = {
  content: ["./app/**/*.{js,ts,jsx,tsx}", "./components/**/*.{js,ts,jsx,tsx}", "./lib/**/*.{ts,tsx}"],
  darkMode: ["selector", '[data-theme="dark"]'],
  theme: {
    extend: {
      colors: {
        canvas: token("canvas"),
        surface: token("surface"),
        sunken: token("sunken"),
        line: token("line"),
        ink: token("ink"),
        muted: token("muted"),
        accent: { DEFAULT: token("accent"), soft: token("accent-soft"), on: token("accent-on") },
        critical: { DEFAULT: token("critical"), soft: token("critical-soft") },
        high: { DEFAULT: token("high"), soft: token("high-soft") },
        good: { DEFAULT: token("good"), soft: token("good-soft") },
        info: { DEFAULT: token("info"), soft: token("info-soft") }
      },
      fontFamily: { mono: ["ui-monospace", "SFMono-Regular", "Cascadia Code", "Consolas", "monospace"] },
      boxShadow: { pop: "0 1px 2px rgb(0 0 0 / .06), 0 12px 32px -8px rgb(0 0 0 / .22)" }
    }
  },
  plugins: []
};

export default config;

import type { Config } from "tailwindcss";

const config: Config = {
  content: ["./src/**/*.{ts,tsx}"],
  theme: {
    extend: {
      colors: {
        ink: "#0F2744",
        canvas: "#F4F6F9",
        panel: "#FFFFFF",
        line: "#E2E6ED",
        mute: "#5C6778",
        paper: "#122033",
        accent: "#D0122D",
        blue: "#1F4E8C",
        warn: "#C2410C",
        danger: "#B91C1C",
      },
      fontFamily: {
        sans: ["var(--font-ibm)", "system-ui", "sans-serif"],
        mono: ["var(--font-ibm-mono)", "ui-monospace", "monospace"],
      },
    },
  },
  plugins: [],
};

export default config;

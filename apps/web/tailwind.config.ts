import type { Config } from "tailwindcss";

const config: Config = {
  content: [
    "./src/pages/**/*.{js,ts,jsx,tsx,mdx}",
    "./src/components/**/*.{js,ts,jsx,tsx,mdx}",
    "./src/app/**/*.{js,ts,jsx,tsx,mdx}",
  ],
  theme: {
    extend: {
      colors: {
        canvas: "#F8F7FC",
        surface: "#FFFFFF",
        lavender: "#E8E2FA",
        mint: "#DDEEE5",
        powder: "#DDEAF8",
        peach: "#F8E5DB",
        butter: "#F7EDCF",
        ink: "#29243D",
        muted: "#625E73",
        accent: "#7663B9",
        border: "#E7E4EF",
      },
      fontFamily: {
        sans: ["Inter", "-apple-system", "BlinkMacSystemFont", "Segoe UI", "Roboto", "sans-serif"],
        mono: ["JetBrains Mono", "ui-monospace", "SFMono-Regular", "Menlo", "Consolas", "monospace"],
      },
    },
  },
  plugins: [],
};

export default config;

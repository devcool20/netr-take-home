import type { Config } from "tailwindcss";

const config: Config = {
  content: ["./src/**/*.{js,ts,jsx,tsx,mdx}"],
  theme: {
    extend: {
      colors: {
        "canvas-background": "#F5F5F7",
        "surface-card": "#FFFFFF",
        "surface-frosted": "rgba(255, 255, 255, 0.78)",
        "surface-container-lowest": "#FFFFFF",
        "surface-container-low": "#F4F3F8",
        "surface-container": "#EFEDF3",
        "surface-container-high": "#E9E7ED",
        "surface-variant": "#E3E2E7",
        "text-primary": "#1D1D1F",
        "text-secondary": "#6E6E73",
        "text-tertiary": "#86868B",
        "system-blue": "#007AFF",
        "system-green": "#34C759",
        "system-orange": "#FF9F0A",
        "system-red": "#FF3B30",
        primary: "#0058BC",
        "primary-fixed": "#D8E2FF",
        secondary: "#006E28",
        "secondary-container": "#6FFB85",
        tertiary: "#845000",
        "error-container": "#FFDAD6",
      },
      borderRadius: {
        bento: "26px",
        nested: "18px",
        sheet: "28px",
      },
      fontFamily: {
        sans: [
          "var(--font-inter)",
          "-apple-system",
          "BlinkMacSystemFont",
          '"SF Pro Text"',
          '"SF Pro Display"',
          "sans-serif",
        ],
      },
      boxShadow: {
        bento: "0 4px 24px rgba(0, 0, 0, 0.04)",
        "bento-hover": "0 8px 32px rgba(0, 0, 0, 0.07)",
        pill: "0 2px 8px rgba(0, 0, 0, 0.08)",
        sheet: "0 24px 70px rgba(0, 0, 0, 0.18)",
        spotlight: "0 12px 40px rgba(0, 0, 0, 0.12)",
      },
    },
  },
  plugins: [],
};

export default config;

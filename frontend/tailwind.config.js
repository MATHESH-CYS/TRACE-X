/** @type {import('tailwindcss').Config} */
export default {
  content: ["./index.html", "./src/**/*.{js,jsx}"],
  theme: {
    extend: {
      colors: {
        forensic: {
          bg: "#171720",
          sidebar: "#1D1D29",
          header: "#191923",
          surface: "#1D1D29",
          card: "#22222F",
          elevated: "#282835",
          border: "#343443",
          accent: "#F59E42",
          teal: "#00D6C9",
          blue: "#7C9CFF",
          ink: "#F4F4F7",
          secondary: "#A2A2B3",
          muted: "#747486",
        },
        status: {
          critical: "#EF4444",
          high: "#F97316",
          medium: "#FBBF24",
          success: "#22C55E",
          info: "#60A5FA",
        },
      },
      fontFamily: {
        sans: ["Inter", "system-ui", "-apple-system", "sans-serif"],
        display: ['"Space Grotesk"', "Inter", "system-ui", "sans-serif"],
        mono: ['"JetBrains Mono"', "ui-monospace", "SFMono-Regular", "monospace"],
      },
    },
  },
  plugins: [],
};

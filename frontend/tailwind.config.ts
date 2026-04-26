import type { Config } from "tailwindcss";

export default {
  content: ["./index.html", "./src/**/*.{ts,tsx}"],
  theme: {
    extend: {
      colors: {
        brand: {
          50: "#eef8ff",
          100: "#d9efff",
          200: "#b6e1ff",
          300: "#84ceff",
          400: "#4ab2ff",
          500: "#1d93f2",
          600: "#0f76d0",
          700: "#115ea7",
          800: "#154f86",
          900: "#19436f"
        }
      },
      boxShadow: {
        soft: "0 12px 30px -16px rgba(10, 37, 64, 0.35)"
      }
    }
  },
  plugins: []
} satisfies Config;

/** @type {import('tailwindcss').Config} */
export default {
  content: [
    "./index.html",
    "./src/**/*.{js,ts,jsx,tsx}",
  ],
  theme: {
    extend: {
      colors: {
        // Approved Spot brand palette — do not modify without updating docs/BRAND.md
        spot: {
          navy:  '#173B5E',   // primary brand / navigation / buttons
          cream: '#F5F1E8',   // off-white / beige background
          blue:  '#8FB6D8',   // light blue accent / investigation
          slate: '#A8B9C9',   // blue-gray neutral / borders
        },
      },
      fontFamily: {
        sans: ['-apple-system', 'BlinkMacSystemFont', 'Segoe UI', 'system-ui', 'sans-serif'],
      },
    },
  },
  plugins: [],
}

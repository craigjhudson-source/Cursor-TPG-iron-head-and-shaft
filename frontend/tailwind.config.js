/** @type {import('tailwindcss').Config} */
export default {
  content: [
    "./index.html",
    "./src/**/*.{js,ts,jsx,tsx}",
  ],
  theme: {
    extend: {
      fontFamily: {
        sans: ['DM Sans', 'system-ui', 'sans-serif'],
        mono: ['JetBrains Mono', 'monospace'],
      },
      colors: {
        turf: {
          50: '#f0f7f0',
          100: '#dcecdc',
          200: '#bdd9bd',
          300: '#8fbd8f',
          400: '#5d9a5d',
          500: '#3d7d3d',
          600: '#2d622d',
          700: '#254e25',
          800: '#203f20',
          900: '#1b351b',
        },
        range: {
          50: '#faf6f0',
          100: '#f0e6d4',
          200: '#e0c9a8',
          300: '#c9a570',
          400: '#b88648',
          500: '#a96f3a',
          600: '#8f5a32',
          700: '#73462b',
          800: '#5e3a27',
          900: '#503224',
        },
      },
    },
  },
  plugins: [],
}

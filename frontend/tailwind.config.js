/** @type {import('tailwindcss').Config} */
export default {
  content: ['./index.html', './src/**/*.{js,ts,jsx,tsx}'],
  darkMode: 'class',
  theme: {
    extend: {
      colors: {
        cherry: {
          DEFAULT: '#2A0C1B',
          deep: '#190610',
          soft: '#3E1529',
        },
        carousel: {
          DEFAULT: '#FFE0EB',
          light: '#FFF3F7',
          muted: '#F8C6D8',
        },
        perfectrose: {
          DEFAULT: '#BE2C55',
          hover: '#9E2145',
          light: '#D94B72',
        },
      },
      fontFamily: {
        sans: ['Inter', 'system-ui', '-apple-system', 'Segoe UI', 'Roboto', 'sans-serif'],
        serif: ['Newsreader', 'Georgia', 'Cambria', 'serif'],
        mono: ['JetBrains Mono', 'ui-monospace', 'SFMono-Regular', 'monospace'],
      },
    },
  },
  plugins: [],
}

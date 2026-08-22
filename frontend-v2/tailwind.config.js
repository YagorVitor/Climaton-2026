/** @type {import('tailwindcss').Config} */
export default {
  content: ['./index.html', './src/**/*.{js,jsx}'],
  theme: {
    extend: {
      colors: {
        ink: '#10201e',
        forest: {
          950: '#071c1a',
          900: '#0b2925',
          800: '#123a34',
          700: '#185046',
        },
        mint: {
          50: '#f2fbf7',
          100: '#dcf5e8',
          300: '#87d7ae',
          500: '#2fb67c',
          600: '#219568',
        },
        sand: '#f4f1e9',
      },
      boxShadow: {
        panel: '0 18px 60px rgba(9, 38, 34, 0.16)',
        soft: '0 10px 30px rgba(9, 38, 34, 0.1)',
        float: '0 18px 60px rgba(9, 38, 34, 0.16)',
      },
      fontFamily: {
        sans: ['Inter', 'ui-sans-serif', 'system-ui', 'sans-serif'],
        display: ['Manrope', 'Inter', 'ui-sans-serif', 'system-ui', 'sans-serif'],
      },
    },
  },
  plugins: [],
}

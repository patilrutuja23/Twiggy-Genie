/** @type {import('tailwindcss').Config} */
export default {
  content: ['./index.html', './src/**/*.{js,ts,jsx,tsx}'],
  theme: {
    extend: {
      colors: {
        cream: '#FAF7F2',
        sand: '#F2ECE3',
        ink: '#18181B',
        muted: '#6B6660',
        accent: {
          DEFAULT: '#E85D2A',
          hover: '#D24C1B',
          soft: '#FDF0EA',
        },
        leaf: {
          DEFAULT: '#1E7A4C',
          soft: '#EBF6EF',
        },
        amberwarm: {
          DEFAULT: '#B45309',
          soft: '#FEF3C7',
        },
      },
      fontFamily: {
        display: ['"Space Grotesk"', 'system-ui', 'sans-serif'],
        sans: ['"Plus Jakarta Sans"', 'system-ui', 'sans-serif'],
      },
      boxShadow: {
        card: '0 1px 2px rgba(24,24,27,0.04), 0 8px 24px -12px rgba(24,24,27,0.08)',
        lift: '0 12px 32px -12px rgba(232,93,42,0.28)',
      },
    },
  },
  plugins: [],
}

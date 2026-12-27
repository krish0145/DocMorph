/** @type {import('tailwindcss').Config} */
export default {
  content: ['./index.html', './src/**/*.{ts,tsx}'],
  darkMode: 'class',
  theme: {
    extend: {
      fontFamily: {
        sans: ['Inter', 'ui-sans-serif', 'system-ui', '-apple-system', 'sans-serif'],
      },
      colors: {
        dm: {
          bg: 'rgb(var(--dm-bg) / <alpha-value>)',
          secondary: 'rgb(var(--dm-bg-secondary) / <alpha-value>)',
          card: 'rgb(var(--dm-card) / <alpha-value>)',
          border: 'rgb(var(--dm-border) / <alpha-value>)',
          primary: 'rgb(var(--dm-text-primary) / <alpha-value>)',
          muted: 'rgb(var(--dm-text-secondary) / <alpha-value>)',
          accent: '#6366F1',
          violet: '#8B5CF6',
          success: '#22C55E',
          warning: '#F59E0B',
          error: '#EF4444',
        },
      },
      borderRadius: {
        '2xl': '1rem',
        '3xl': '1.5rem',
      },
      boxShadow: {
        soft: '0 8px 30px rgba(0, 0, 0, 0.12)',
        glow: '0 0 40px rgba(99, 102, 241, 0.18)',
      },
    },
  },
  plugins: [],
};

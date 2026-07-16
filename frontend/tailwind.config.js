/** @type {import('tailwindcss').Config} */
export default {
  content: ['./index.html', './src/**/*.{ts,tsx}'],
  theme: {
    extend: {
      fontFamily: {
        display: ['"DM Serif Display"', 'Georgia', 'serif'],
        body: ['"DM Sans"', 'sans-serif'],
        mono: ['"JetBrains Mono"', '"Fira Code"', 'monospace'],
      },
      colors: {
        slate: {
          950: '#020817',
          925: '#070f1e',
          900: '#0f172a',
          850: '#111827',
          800: '#1e293b',
          750: '#1f2d42',
          700: '#334155',
          600: '#475569',
          400: '#94a3b8',
          300: '#cbd5e1',
          200: '#e2e8f0',
          100: '#f1f5f9',
        },
        teal: {
          400: '#2dd4bf',
          500: '#14b8a6',
          600: '#0d9488',
        },
        emerald: { 400: '#34d399', 500: '#10b981' },
        amber:   { 400: '#fbbf24', 500: '#f59e0b' },
        rose:    { 400: '#fb7185', 500: '#f43f5e' },
        violet:  { 400: '#a78bfa', 500: '#8b5cf6' },
      },
      animation: {
        'pulse-slow': 'pulse 3s cubic-bezier(0.4, 0, 0.6, 1) infinite',
        'radar':      'radar 3s linear infinite',
        'slide-up':   'slideUp 0.4s ease-out',
        'fade-in':    'fadeIn 0.3s ease-out',
        'score-fill': 'scoreFill 1s ease-out forwards',
        'glow':       'glow 2s ease-in-out infinite alternate',
      },
      keyframes: {
        radar: {
          '0%':   { transform: 'rotate(0deg)' },
          '100%': { transform: 'rotate(360deg)' },
        },
        slideUp: {
          '0%':   { transform: 'translateY(12px)', opacity: '0' },
          '100%': { transform: 'translateY(0)',    opacity: '1' },
        },
        fadeIn: {
          '0%':   { opacity: '0' },
          '100%': { opacity: '1' },
        },
        scoreFill: {
          '0%':   { width: '0%' },
          '100%': { width: 'var(--score-width)' },
        },
        glow: {
          '0%':   { boxShadow: '0 0 5px rgba(45,212,191,0.3)' },
          '100%': { boxShadow: '0 0 20px rgba(45,212,191,0.7), 0 0 40px rgba(45,212,191,0.2)' },
        },
      },
      backgroundImage: {
        'grid-slate': "linear-gradient(rgba(45,212,191,0.03) 1px,transparent 1px),linear-gradient(90deg,rgba(45,212,191,0.03) 1px,transparent 1px)",
        'gradient-radial': 'radial-gradient(var(--tw-gradient-stops))',
      },
      backgroundSize: {
        'grid': '40px 40px',
      },
    },
  },
  plugins: [],
}

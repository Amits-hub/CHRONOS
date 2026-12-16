/** @type {import('tailwindcss').Config} */
export default {
  content: ['./index.html', './src/**/*.{js,ts,jsx,tsx}'],
  theme: {
    extend: {
      colors: {
        ink: {
          950: 'var(--ink-950)',
          900: 'var(--ink-900)',
          800: 'var(--ink-800)',
          700: 'var(--ink-700)',
        },
        paper: {
          DEFAULT: 'var(--paper)',
          dim: 'var(--paper-dim)',
        },
        amber: {
          DEFAULT: 'var(--amber)',
          glow: 'var(--amber-glow)',
        },
        ember: {
          DEFAULT: 'var(--ember)',
        },
        teal: {
          DEFAULT: 'var(--teal)',
        },
        muted: {
          DEFAULT: 'var(--muted)',
        },
      },
      fontFamily: {
        serif: ['Newsreader', 'Georgia', 'serif'],
        sans: ['"Inter Tight"', 'system-ui', 'sans-serif'],
        mono: ['"JetBrains Mono"', 'monospace'],
      },
      boxShadow: {
        'paper-inner': 'inset 0 1px 3px rgba(0, 0, 0, 0.08), inset 0 0 1px rgba(0, 0, 0, 0.05)',
        'amber-glow': '0 0 20px rgba(255, 176, 0, 0.25)',
      },
    },
  },
  plugins: [],
};

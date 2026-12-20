import React, { createContext, useContext, useEffect, useState } from 'react';

interface ThemeContextValue {
  darkMode: boolean;
  toggleDarkMode: () => void;
  largeFont: boolean;
  highContrast: boolean;
  setA11yModes: (opts: { largeFont?: boolean; highContrast?: boolean }) => void;
}

const ThemeContext = createContext<ThemeContextValue | null>(null);

export const ThemeProvider: React.FC<{ children: React.ReactNode }> = ({ children }) => {
  const [darkMode, setDarkMode] = useState<boolean>(() => {
    const saved = localStorage.getItem('vivaguard_theme');
    return saved ? saved === 'dark' : true;
  });
  const [largeFont, setLargeFont] = useState(false);
  const [highContrast, setHighContrast] = useState(false);

  useEffect(() => {
    const root = document.documentElement;
    if (darkMode) {
      root.classList.add('dark');
      localStorage.setItem('vivaguard_theme', 'dark');
    } else {
      root.classList.remove('dark');
      localStorage.setItem('vivaguard_theme', 'light');
    }
  }, [darkMode]);

  useEffect(() => {
    const body = document.body;
    body.classList.toggle('a11y-large-font', largeFont);
    body.classList.toggle('a11y-high-contrast', highContrast);
  }, [largeFont, highContrast]);

  const toggleDarkMode = () => setDarkMode((d) => !d);

  const setA11yModes = (opts: { largeFont?: boolean; highContrast?: boolean }) => {
    if (opts.largeFont !== undefined) setLargeFont(opts.largeFont);
    if (opts.highContrast !== undefined) setHighContrast(opts.highContrast);
  };

  return (
    <ThemeContext.Provider value={{ darkMode, toggleDarkMode, largeFont, highContrast, setA11yModes }}>
      {children}
    </ThemeContext.Provider>
  );
};

export function useTheme() {
  const ctx = useContext(ThemeContext);
  if (!ctx) throw new Error('useTheme must be used inside ThemeProvider');
  return ctx;
}

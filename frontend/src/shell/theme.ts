// Light or dark. Normally the computer's own setting decides, and here you can overrule it.

export type Theme = "system" | "light" | "dark";
const KEY = "theme";

export function savedTheme(): Theme {
  const saved = localStorage.getItem(KEY);
  return saved === "light" || saved === "dark" ? saved : "system";
}

/** Every colour in styles/base.css has two versions. `color-scheme` is what picks one of them. */
export function applyTheme(theme: Theme) {
  localStorage.setItem(KEY, theme);
  document.documentElement.style.colorScheme = theme === "system" ? "light dark" : theme;
}

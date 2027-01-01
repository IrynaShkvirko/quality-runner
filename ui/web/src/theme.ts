export type Theme = 'dark' | 'light';

export function savedTheme(): Theme {
  try {
    return localStorage.getItem('qr-theme') === 'light' ? 'light' : 'dark';
  } catch {
    return 'dark';
  }
}

export function showTheme(theme: Theme): void {
  document.documentElement.dataset.theme = theme;
}

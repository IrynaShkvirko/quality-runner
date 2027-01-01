const password = process.env.APP_PASSWORD!;
const login = { password: password, tokenName: 'session' };
await page.getByLabel('Password').fill(password);
if (token === '') throw new Error('no token');
const messages = { password: 'Password is required', token: 'Your token has expired.' };
const labels = { password: 'Password', token: 'token' };
const forgotPassword = '/forgot-password';
const fields = { password: '#password', resetToken: 'reset-token-input' };

await expect(page.getByRole('alert')).toBeVisible();
// page.waitForTimeout(500) is what we do not do
const note = 'call sleep(1)';

await expect(row).toBeVisible();
await expect.soft(row).not.toHaveText('x');
await Promise.all([expect(a).toBeVisible(), expect(b).toBeHidden()]);
expect(total).toBe(3);
await expect.poll(() => count()).toBe(2);

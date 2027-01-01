expect(row).toBeVisible();
expect.soft(row).not.toHaveText('x');
expect.poll(() => count()).toBe(2);

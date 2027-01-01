# TypeScript profile: `@playwright/test`

Use with [test-rules.md](test-rules.md). Where the repository already does one of these things its own way, follow the
repository.

## Layout for a new `e2e/` folder
```
e2e/
  package.json  playwright.config.ts  tsconfig.json  .gitignore
  fixtures.ts            test and expect for every spec
  pages/                 one page object per screen
  api/schemas/           response schemas
  data/                  factories
  tests/{feature}/       {area}.ui.spec.ts · {area}.api.spec.ts · {journey}.e2e.spec.ts
```
`playwright.config.ts` takes `baseURL` from `BASE_URL` and sets `trace: 'retain-on-failure'`. `.gitignore` covers
`node_modules/`, `test-results/`, `playwright-report/` and the saved sign-in state.

## Sign-in
Sign in once per role for the whole run and reuse the saved state: login is often rate limited, and every repeat and
red check signs in again otherwise. A setup project (`testMatch: /.*\.setup\.ts/`, listed in the others' `dependencies`)
writes `playwright/.auth/{role}.json`, which `.gitignore` covers, and keeps a recent one: every run of the runner
repeats the setup. Specs take it with `test.use({ storageState })`; API tests read the token from the same file. A test of sign-in itself starts signed out.

```ts
// tests/auth.setup.ts
import { test as setup, expect } from '@playwright/test';
import { existsSync, statSync } from 'node:fs';

const state = 'playwright/.auth/admin.json';
const fresh = () => existsSync(state) && Date.now() - statSync(state).mtimeMs < 30 * 60_000;

setup('sign in as admin', async ({ page }) => {
  if (fresh()) return;
  await page.goto('/login');
  await page.getByLabel('Email').fill(process.env.ADMIN_EMAIL!);
  await page.getByLabel('Password').fill(process.env.ADMIN_PASS!);
  await page.getByRole('button', { name: 'Login' }).click();
  await expect(page.getByRole('navigation')).toBeVisible();
  await page.context().storageState({ path: state });
});
```

## Page object
Locators are getters, actions are methods. A page object does not assert.

```ts
// pages/orders.page.ts
import type { Locator, Page } from '@playwright/test';

export class OrdersPage {
  constructor(private readonly page: Page) {}

  get createButton(): Locator {
    return this.page.getByRole('button', { name: 'New order' });
  }

  get titleField(): Locator {
    return this.page.getByLabel('Title');
  }

  row(title: string): Locator {
    return this.page.getByRole('row').filter({ hasText: title });
  }

  async create(title: string): Promise<void> {
    await this.createButton.click();
    await this.titleField.fill(title);
    await this.page.getByRole('button', { name: 'Save' }).click();
  }
}
```

## Schema and data
```ts
// api/schemas/order.ts
import * as z from 'zod';

export const Order = z.strictObject({ id: z.uuid(), title: z.string() });
export type Order = z.infer<typeof Order>;
```

```ts
// data/order.ts
import { faker } from '@faker-js/faker';

export function newOrder(): { title: string } {
  return { title: `${process.env.TEST_DATA_PREFIX ?? 'QA-LIVE-'}${faker.string.alphanumeric(8)}` };
}
```

## Fixtures
Specs import `test` and `expect` from here. Setup runs before `use`, cleanup after it, so cleanup also runs when the
test fails.

```ts
// fixtures.ts
import { test as base, expect } from '@playwright/test';
import * as z from 'zod';
import { Order } from './api/schemas/order';
import { newOrder } from './data/order';
import { OrdersPage } from './pages/orders.page';

export const test = base.extend<{ ordersPage: OrdersPage; order: Order; createdTitles: string[] }>({
  ordersPage: async ({ page }, use) => {
    await use(new OrdersPage(page));
  },
  order: async ({ request }, use) => {
    const created = await request.post('/api/orders', { data: newOrder() });
    expect(created.ok()).toBeTruthy();
    const order = Order.parse(await created.json());
    await use(order);
    const removed = await request.delete(`/api/orders/${order.id}`);
    expect(removed.ok()).toBeTruthy();
  },
  createdTitles: async ({ request }, use) => {
    const titles: string[] = [];
    await use(titles);
    const listed = await request.get('/api/orders');
    for (const order of z.array(Order).parse(await listed.json())) {
      if (titles.includes(order.title)) await request.delete(`/api/orders/${order.id}`);
    }
  },
});

export { expect };
```
An order the test creates through the UI is removed the same way: the `createdTitles` fixture deletes, after `use`,
every order with a title the test registered.

## Spec
The case id is a `tc` annotation. Steps follow the case: Given, When, Then.

```ts
// tests/orders/list.ui.spec.ts
import { test, expect } from '../../fixtures';

test('a created order is listed', { annotation: { type: 'tc', description: 'PROJ-12/TC-1.2' } },
  async ({ ordersPage, order, page }) => {
    await test.step('WHEN the orders screen is opened', async () => {
      await page.goto('/orders');
    });
    await test.step('THEN the order is in the list', async () => {
      await expect(ordersPage.row(order.title)).toBeVisible();
    });
  });
```

A case with a filed bug:

```ts
// tests/orders/create.ui.spec.ts
import { test, expect } from '../../fixtures';
import { newOrder } from '../../data/order';

test('a title over 25 characters is refused', { annotation: { type: 'tc', description: 'PROJ-12/TC-1.3' } },
  async ({ ordersPage, page, createdTitles }) => {
    test.fail(true, 'PROJ-45: a title over 25 characters is saved');
    const title = newOrder().title.padEnd(26, 'x');
    createdTitles.push(title);                       // the bug saves it, so it has to be removed
    await page.goto('/orders');
    await ordersPage.create(title);
    await expect(page.getByRole('alert')).toHaveText('Title is too long');
  });

test('an order can be created', { annotation: { type: 'tc', description: 'PROJ-12/TC-1.1' } },
  async ({ ordersPage, page, createdTitles }) => {
    const { title } = newOrder();
    createdTitles.push(title);
    await page.goto('/orders');
    await ordersPage.create(title);
    await expect(ordersPage.row(title)).toBeVisible();
  });
```

Call `test.fail` inside the body, as above. `test.fail('title', …)` and a describe-level `test.fail()` take a failed
fixture or hook for the bug, and the check refuses any expected failure thrown outside the test's own body.

## Assertions and waiting
Use the retrying forms: `await expect(locator).toBeVisible()`, `.toHaveText()`, `.toHaveCount()`, `expect.poll()` for
data. `page.waitForTimeout()` is never used. Start `page.waitForResponse()` before the action that causes the response.

## Before a commit
`check-test-rules.py --feature {feature}` (in `../quality-runner/scripts/automation/`), `npx tsc --noEmit`, the repository's lint. The repeated runs are
`check-tests.py`'s, not the writer's.

# Python profile: `pytest-playwright`

Use with [test-rules.md](test-rules.md). Where the repository already does one of these things its own way, follow the
repository. The synchronous API is used throughout.

## Layout for a new `e2e/` folder
```
e2e/
  pyproject.toml  conftest.py  .gitignore
  pages/                 one page object per screen
  api/schemas/           response models
  data/                  factories
  tests/{feature}/       test_{area}_ui.py · test_{area}_api.py · test_{journey}_e2e.py
```
Copy `pyproject.toml`, `conftest.py` and `.gitignore` from [assets/python](../assets/python/). Its
`tests/test_example.py` tries the setup and is not committed. Install inside the worktree:

    python3 -m venv .venv && .venv/bin/pip install . && .venv/bin/playwright install chromium

## Sign-in
Sign in once per role and reuse the saved state: login is often rate limited, and every repeat starts pytest again. A
session fixture in `conftest.py` writes `playwright/.auth/{role}.json`, which `.gitignore` covers, and keeps a recent
one. A test of sign-in itself uses the plain `page`, which starts signed out.
Add what follows to the starter's `conftest.py` with one set of imports at the top.

```python
# conftest.py
import os
import time
from pathlib import Path

import pytest
from playwright.sync_api import Browser, Page

ADMIN_STATE = Path(__file__).parent / "playwright/.auth/admin.json"


@pytest.fixture(scope="session")
def admin_state(browser: Browser, base_url: str) -> Path:
    if ADMIN_STATE.is_file() and time.time() - ADMIN_STATE.stat().st_mtime < 30 * 60:
        return ADMIN_STATE
    context = browser.new_context(base_url=base_url)
    page = context.new_page()
    page.goto("/login")
    page.get_by_label("Email").fill(os.environ["ADMIN_EMAIL"])
    page.get_by_label("Password").fill(os.environ["ADMIN_PASS"])
    page.get_by_role("button", name="Login").click()
    page.get_by_role("navigation").wait_for()
    context.storage_state(path=ADMIN_STATE)
    context.close()
    return ADMIN_STATE


@pytest.fixture
def admin_page(new_context, admin_state: Path) -> Page:
    return new_context(storage_state=admin_state).new_page()
```
API tests take the token from the same file, and the fixture calls `pytest.fail` unless one request succeeds with it.

## Page object
Locators are properties, actions are methods. A page object does not assert.

```python
# pages/orders_page.py
from playwright.sync_api import Locator, Page


class OrdersPage:
    def __init__(self, page: Page) -> None:
        self.page = page

    @property
    def create_button(self) -> Locator:
        return self.page.get_by_role("button", name="New order")

    @property
    def title_field(self) -> Locator:
        return self.page.get_by_label("Title")

    def row(self, title: str) -> Locator:
        return self.page.get_by_role("row").filter(has_text=title)

    def open(self) -> None:
        self.page.goto("/orders")

    def create(self, title: str) -> None:
        self.create_button.click()
        self.title_field.fill(title)
        self.page.get_by_role("button", name="Save").click()
```

## Schema and data
An unknown field fails the model, and no type is converted. Validate the JSON text, so that ids and dates sent as
strings are read.

```python
# api/schemas/order.py
from uuid import UUID

from pydantic import BaseModel, ConfigDict, TypeAdapter


class Order(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    id: UUID
    title: str


ORDERS = TypeAdapter(list[Order])
```

```python
# data/order.py
import os

from faker import Faker

fake = Faker()


def new_order() -> dict[str, str]:
    prefix = os.environ.get("TEST_DATA_PREFIX") or "QA-LIVE-"
    return {"title": f"{prefix}{fake.pystr(min_chars=8, max_chars=8)}"}
```

## Fixtures
Setup runs before `yield`, cleanup after it, so cleanup also runs when the test fails. It does not run when the setup
itself fails: create one thing per fixture.

```python
# conftest.py (continued)
from collections.abc import Iterator

from playwright.sync_api import APIRequestContext

from api.schemas.order import ORDERS, Order
from data.order import new_order
from pages.orders_page import OrdersPage


@pytest.fixture
def orders_page(admin_page: Page) -> OrdersPage:
    return OrdersPage(admin_page)


@pytest.fixture
def order(api: APIRequestContext) -> Iterator[Order]:
    created = api.post("/api/orders", data=new_order())
    if not created.ok:
        pytest.fail(f"the order was not created: {created.status}")
    order = Order.model_validate_json(created.body())
    yield order
    if not api.delete(f"/api/orders/{order.id}").ok:
        pytest.fail(f"order {order.id} was not removed")


@pytest.fixture
def created_titles(api: APIRequestContext) -> Iterator[list[str]]:
    titles: list[str] = []
    yield titles
    for order in ORDERS.validate_json(api.get("/api/orders").body()):
        if order.title in titles and not api.delete(f"/api/orders/{order.id}").ok:
            pytest.fail(f"order {order.id} was not removed")
```
An order the test creates through the UI is removed the same way: register its title in `created_titles`.

## Test
The case id is a `tc` marker. Comments follow the case: Given, When, Then.

```python
# tests/orders/test_list_ui.py
import pytest
from playwright.sync_api import expect

from api.schemas.order import Order
from pages.orders_page import OrdersPage


@pytest.mark.tc("PROJ-12/TC-1.2")
def test_a_created_order_is_listed(order: Order, orders_page: OrdersPage) -> None:
    # WHEN the orders screen is opened
    orders_page.open()
    # THEN the order is in the list
    expect(orders_page.row(order.title)).to_be_visible()
```

A case with a filed bug is strict, so a fix turns it red. `raises=AssertionError` takes any failed `assert` or `expect`
for the bug, a missing element included. So everything before the assertion about the bug, fixtures and the case's
other expectations too, uses `wait_for()` or `pytest.fail`, whose failures turn the test red. Where that assertion is
about an element's text, read it first with `inner_text()`, which times out when it is missing. What follows it does not
run until the bug is fixed.

```python
# tests/orders/test_create_ui.py
import pytest
from playwright.sync_api import expect

from data.order import new_order
from pages.orders_page import OrdersPage


@pytest.mark.tc("PROJ-12/TC-1.3")
@pytest.mark.xfail(strict=True, raises=AssertionError, reason="PROJ-45: a title over 25 characters is saved")
def test_a_title_over_25_characters_is_refused(orders_page: OrdersPage, created_titles: list[str]) -> None:
    title = new_order()["title"].ljust(26, "x")
    created_titles.append(title)                     # the bug saves it, so it has to be removed
    orders_page.open()
    orders_page.create(title)
    expect(orders_page.page.get_by_role("alert")).to_have_text("Title is too long")


@pytest.mark.tc("PROJ-12/TC-1.1")
def test_an_order_can_be_created(orders_page: OrdersPage, created_titles: list[str]) -> None:
    title = new_order()["title"]
    created_titles.append(title)
    orders_page.open()
    orders_page.create(title)
    expect(orders_page.row(title)).to_be_visible()
```

## Assertions and waiting
Use the retrying forms: `expect(locator).to_be_visible()`, `.to_have_text()`, `.to_have_count()`. A plain `assert` is
for a value already received, such as an API body. `page.wait_for_timeout()` and `time.sleep()` are never used. Start
`with page.expect_response(...)` around the action that causes the response.

## Before a commit
`check-test-rules.py --feature {feature}` (in `../quality-runner/scripts/automation/`), the repository's lint and type
check. The repeated runs are `check-tests.py`'s, not the writer's.

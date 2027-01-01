"""The shape of a test, to try the setup with. Not part of any plan: never commit it."""
import re

import pytest
from playwright.sync_api import Page, expect


@pytest.mark.tc("EXAMPLE/TC-1.1")
def test_the_application_opens(page: Page) -> None:
    # WHEN the application is opened
    response = page.goto("/")
    # THEN it answers and names itself
    assert response is not None and response.ok
    expect(page).to_have_title(re.compile(r"\S"))

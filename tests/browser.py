import os, sys
from pathlib import Path
from playwright.sync_api import sync_playwright

url = sys.argv[1] if len(sys.argv) > 1 else Path("web/index.html").resolve().as_uri()
with sync_playwright() as p:
    browser = p.chromium.launch(channel=os.getenv("BROWSER_CHANNEL"))
    for width in (390, 1440):
        page = browser.new_page(viewport=dict(width=width, height=900))
        errors = []
        page.on("pageerror", lambda error: errors.append(str(error)))
        page.goto(url)
        page.wait_for_selector(".reuse")
        toggle = page.locator("#toggle")
        toggle.click()
        progress = page.locator("#progress")
        before = progress.inner_text()
        page.wait_for_timeout(750)
        assert before == progress.inner_text()
        toggle.press("Enter")
        page.wait_for_function(
            "value=>document.querySelector('#progress').textContent!==value", arg=before
        )
        page.locator("#reset").click()
        assert page.locator("#percent").inner_text() in ("0%", "1%")
        assert page.evaluate("document.documentElement.scrollWidth<=innerWidth")
        assert not errors, errors
        print(width, "passed")
        page.close()
    browser.close()

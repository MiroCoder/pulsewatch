"""Capture the actual dashboard using deterministic demo API responses."""
from pathlib import Path
import re
from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "docs" / "screenshots"
OUT.mkdir(parents=True, exist_ok=True)
URLS = ["https://example.com/", "https://github.com/", "https://www.python.org/", "https://opal.com/"]
MONITORS = [
    dict(id=i+1, name=name, url=url, is_active=i != 3, interval_seconds=60)
    for i, (name, url) in enumerate(zip(["Example", "GitHub", "Python", "Opal"], URLS))
]
LATENCIES = [89, 92, 83, 106, 96, 91, 128, 103, 95, 92, 115, 99, 87, 94, 103, 90, 112, 95]

def respond(route):
    path = route.request.url.split("pulsewatch.test", 1)[-1].split("?")[0]
    if path == "/":
        route.fulfill(status=200, content_type="text/html", body=(ROOT / "app/static/dashboard.html").read_text(encoding="utf-8"))
        return
    if path == "/auth/login":
        data = {"access_token": "demo-token", "token_type": "bearer"}
    elif path in ("/incidents", "/notifications"):
        data = []
    elif path == "/monitors":
        data = MONITORS
    elif path == "/dashboard/trusted-urls":
        data = URLS
    else:
        match = re.fullmatch(r"/monitors/(\d+)/(\w+)", path)
        if not match:
            route.fulfill(status=404, json={"detail": "Not found"})
            return
        mid, endpoint = int(match[1]), match[2]
        if endpoint == "history":
            data = [dict(latency_ms=v, status_code=200, error=None) for v in reversed(LATENCIES)]
            if mid == 3:
                data.insert(0, dict(latency_ms=None, status_code=None, error="Timeout"))
        elif endpoint == "availability":
            data = dict(total_checks=1440, successful_checks=1437 if mid == 3 else 1440)
        elif endpoint == "stats":
            data = dict(average_latency_ms=sum(LATENCIES)/len(LATENCIES))
        elif endpoint == "incidents":
            data = [dict(reason="HTTP timeout", started_at="2026-12-15T10:12:00Z", resolved_at="2026-12-15T10:15:00Z")]
        else:
            route.fulfill(status=404, json={"detail": "Not found"})
            return
    route.fulfill(json=data)

with sync_playwright() as p:
    browser = p.chromium.launch()
    page = browser.new_page(viewport={"width": 1440, "height": 1000}, device_scale_factor=1, timezone_id="UTC")
    page.route("https://pulsewatch.test/**", respond)
    page.goto("https://pulsewatch.test/")
    page.get_by_label("Email").fill("demo@example.com")
    page.get_by_label("Password").fill("DemoPassword123!")
    page.get_by_role("button", name="Sign in", exact=True).click()
    page.wait_for_function("document.querySelector('#status').textContent.startsWith('Updated')")
    page.screenshot(path=OUT / "dashboard.png", full_page=True)
    page.get_by_role("button", name="+ Add monitor").click()
    page.locator("dialog").wait_for(state="visible")
    page.screenshot(path=OUT / "add-monitor.png", full_page=True)
    browser.close()

"""End-to-end browser tests with Playwright, plus axe-core accessibility scans.

They start the real app on a free local port and drive a real browser. Browser choice:
PW_CHANNEL (for example "msedge" or "chrome") if set, else Playwright's bundled Chromium, else the
locally installed Edge. If no browser can be launched the tests are skipped, not failed, so the
fast unit suite still runs anywhere. CI installs Chromium and runs them for real.
"""

from __future__ import annotations

import json
import os
import re
import socket
import threading
import time
from pathlib import Path
from urllib.parse import quote

import pytest

pytest.importorskip("playwright")
pytest.importorskip("axe_playwright_python")

import httpx  # noqa: E402
import uvicorn  # noqa: E402
from axe_playwright_python.sync_playwright import Axe  # noqa: E402
from playwright.sync_api import Page, expect, sync_playwright  # noqa: E402

pytestmark = pytest.mark.e2e

ROOT = Path(__file__).resolve().parents[2]
I18N = {
    lang: json.loads((ROOT / "i18n" / f"{lang}.json").read_text(encoding="utf-8"))
    for lang in ("en", "hi", "mr")
}
SCAM = (
    "Dear customer your SBI account KYC expires today. Update now at http://sbi-kyc-update.xyz/login "
    "or account will be blocked. Share OTP received to verify."
)
GENUINE = "Your OTP for login to HDFC Bank NetBanking is 482913. Valid for 5 minutes. Do not share this OTP with anyone."


def _free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


@pytest.fixture(scope="session")
def base_url():
    from app.main import create_app

    port = _free_port()
    server = uvicorn.Server(uvicorn.Config(create_app(), host="127.0.0.1", port=port, log_level="warning"))
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()
    url = f"http://127.0.0.1:{port}"
    for _ in range(100):
        try:
            if httpx.get(f"{url}/api/health", timeout=1).status_code == 200:
                break
        except httpx.HTTPError:
            time.sleep(0.1)
    yield url
    server.should_exit = True
    thread.join(timeout=5)


BROWSER = os.environ.get("PW_BROWSER", "chromium")  # chromium (default), firefox or webkit


@pytest.fixture(scope="session")
def browser():
    with sync_playwright() as p:
        launcher = getattr(p, BROWSER)
        # Chromium may fall back to an installed Chrome or Edge; Firefox and WebKit use Playwright's builds.
        tries = [os.environ.get("PW_CHANNEL") or None, None, "msedge"] if BROWSER == "chromium" else [None]
        last = None
        for channel in dict.fromkeys(tries):
            try:
                b = launcher.launch(channel=channel) if channel else launcher.launch()
                break
            except Exception as exc:  # noqa: BLE001 - any launch failure means "try the next browser"
                last = exc
        else:
            if os.environ.get("REQUIRE_BROWSER"):
                pytest.fail(f"REQUIRE_BROWSER is set but no browser could be launched: {last}")
            pytest.skip(f"no browser available for Playwright: {last}")
        yield b
        b.close()


@pytest.fixture
def page(browser, base_url):
    context = browser.new_context(viewport={"width": 1280, "height": 900}, locale="en-IN")
    pg = context.new_page()
    errors: list[str] = []
    pg.on("console", lambda m: errors.append(m.text) if m.type == "error" else None)
    pg.on("pageerror", lambda e: errors.append(str(e)))
    pg.goto(f"{base_url}/#/check")
    expect(pg.locator("#examples li").first).to_be_visible()
    yield pg
    context.close()
    assert not errors, f"browser console errors: {errors}"


def analyse(page: Page, text: str) -> None:
    page.fill("#msg", text)
    page.click("#analyse-btn")
    expect(page.locator("#result .verdict")).to_be_visible()
    expect(page.locator("#result")).to_have_attribute("aria-busy", "false")


# ---------------------------------------------------------------- flows


def test_check_flow_flags_a_scam_and_clears_a_genuine_message(page: Page):
    analyse(page, SCAM)
    assert page.locator("#result .band").first.inner_text().strip() == I18N["en"]["band.likely_scam"]
    score = int(page.locator("#result .gauge text.score").text_content())
    assert score >= 70
    assert page.locator("#result .message mark").count() >= 3
    expect(page.locator("#result")).to_contain_text("KYC")
    page.locator("#result .message mark").first.focus()
    expect(page.locator("#result .flag-detail")).not_to_have_text(I18N["en"]["ui.result.tap_flag"])

    page.click("#clear-btn")
    analyse(page, GENUINE)
    assert page.locator("#result .band").first.inner_text().strip() == I18N["en"]["band.no_strong_signs"]


def test_language_switch_translates_ui_and_results(page: Page):
    page.select_option("#lang-select", "hi")
    expect(page.locator("html")).to_have_attribute("lang", "hi")
    expect(page.locator("#check-title")).to_have_text(I18N["hi"]["ui.check.title"])
    analyse(page, SCAM)
    assert page.locator("#result .band").first.inner_text().strip() == I18N["hi"]["band.likely_scam"]
    page.select_option("#lang-select", "mr")
    expect(page.locator("#check-title")).to_have_text(I18N["mr"]["ui.check.title"])
    page.reload()
    expect(page.locator("#lang-select")).to_have_value("mr")


def test_damage_control_tab_gives_a_checklist(page: Page):
    page.click("a[data-route='help']")
    expect(page.locator("#help-options button").first).to_be_visible()
    page.locator("#help-options button", has_text=I18N["en"]["ui.ctx.already.paid"]).click()
    plan = page.locator("#help-body section")
    expect(plan.locator("h2")).to_be_focused()
    boxes = plan.locator("input[type=checkbox]")
    assert boxes.count() >= 3
    boxes.first.check()
    done = I18N["en"]["ui.help.progress"].format(done=1, total=boxes.count())
    expect(plan.locator("p[aria-live]")).to_have_text(done)


def test_already_paid_context_puts_damage_control_first(page: Page):
    page.click("details summary")
    page.select_option("select[data-ctx='already']", "paid")
    analyse(page, "You have won Rs 25 lakh in KBC lottery. Pay Rs 8,500 processing fee to claim.")
    first = page.locator("#result > section").first
    expect(first).to_have_class(re.compile("alert-card"))
    expect(first).to_contain_text("1930")


def test_keyboard_only_navigation(page: Page):
    if BROWSER == "webkit":
        # Safari moves Tab between form controls only; links need Option+Tab (a user setting, by design).
        page.locator(".skip-link").focus()
    else:
        page.keyboard.press("Tab")
    expect(page.locator(".skip-link")).to_be_focused()
    page.keyboard.press("Enter")
    expect(page.locator("#main")).to_be_focused()
    for _ in range(40):
        page.keyboard.press("Tab")
        if page.evaluate("document.activeElement.id") == "msg":
            break
    else:
        pytest.fail("could not reach the message box by keyboard")
    page.keyboard.type("Your KYC expires today, share the OTP now or your account will be blocked.")
    page.keyboard.press("Control+Enter")
    expect(page.locator("#result-heading")).to_be_focused()
    # every nav tab is reachable by keyboard and activates with Enter
    page.locator("a[data-route='xray']").focus()
    page.keyboard.press("Enter")
    expect(page.locator("#view-xray")).to_be_visible()
    expect(page.locator("#xray-body svg.waterfall")).to_be_visible()


def test_shared_text_opens_in_check_tab_and_leaves_no_trace_in_url(page: Page, base_url: str):
    page.goto(f"{base_url}/#/check?share={quote(SCAM)}")
    expect(page.locator("#result .verdict")).to_be_visible()
    expect(page.locator("#msg")).to_have_value(SCAM)
    assert page.evaluate("location.hash") == "#/check"
    assert "share" not in page.url


def test_service_worker_handles_android_share_post(page: Page, base_url: str):
    page.evaluate("navigator.serviceWorker.ready.then(() => true)")
    page.reload()  # the worker controls the page from the next navigation
    page.wait_for_load_state("networkidle")  # let start-up fetches finish before navigating away
    if BROWSER == "firefox":
        # Playwright's Firefox intercepts page traffic itself, so a worker activates but never controls
        # the page. Web Share Target is a Chromium-on-Android feature anyway.
        assert page.evaluate("navigator.serviceWorker.ready.then(r => r.active.state)") == "activated"
        pytest.skip("Playwright's Firefox cannot hand page control to a service worker")
    assert page.evaluate("Boolean(navigator.serviceWorker.controller)")
    # What the Android share sheet does: a form POST to the manifest's share_target action.
    page.evaluate(
        """(text) => {
            const f = Object.assign(document.createElement("form"), {method: "post", action: "/share"});
            f.enctype = "application/x-www-form-urlencoded";
            for (const [k, v] of [["title", "Messages"], ["text", text]]) {
                f.append(Object.assign(document.createElement("input"), {type: "hidden", name: k, value: v}));
            }
            document.body.append(f);
            f.submit();
        }""",
        SCAM,
    )
    expect(page.locator("#result .verdict")).to_be_visible()
    expect(page.locator("#msg")).to_have_value(SCAM)
    assert page.evaluate("location.hash") == "#/check"
    cached = page.evaluate(
        "caches.keys().then(ks => Promise.all(ks.map(k => caches.open(k)"
        ".then(c => c.keys())))).then(rs => rs.flat().map(r => r.url))"
    )
    assert cached and all(re.search(r"/(css|js|assets)/.+\?v=", u) for u in cached), cached


def test_practice_quiz_scores_answers_and_shows_clues(page: Page, base_url: str):
    examples = httpx.get(f"{base_url}/api/examples?lang=en").json()["examples"]
    page.click("a[data-route='practice']")
    card = page.locator("#practice-body section")
    for n, ex in enumerate(examples, start=1):
        expect(card.locator("h2")).to_have_text(
            I18N["en"]["ui.practice.question"].format(n=n, total=len(examples))
        )
        if n > 1:
            expect(card.locator("h2")).to_be_focused()  # keyboard users land on the new question
        card.get_by_role("button", name=I18N["en"]["ui.practice.scam"], exact=True).click()
        expect(card.locator("h3")).to_have_text(I18N["en"]["ui.practice.clues"])
        if ex["label"] == "scam":
            expect(card.locator(".status")).to_have_text(I18N["en"]["ui.practice.correct"])
            right = sum(e["label"] == "scam" for e in examples[:n])
            expect(card.locator(".card-head .muted")).to_have_text(
                I18N["en"]["ui.practice.score"].format(right=right)
            )
            assert card.locator(".message mark").count() >= 1  # the exact words behind the verdict
            assert card.locator(".clue-list li").count() >= 1
        else:
            expect(card.locator(".status")).to_have_class(re.compile("error"))
        expect(card.locator("button.btn").last).to_be_focused()
        card.locator("button.btn").last.click()
    scams = sum(ex["label"] == "scam" for ex in examples)
    final = I18N["en"]["ui.practice.final"].format(right=scams, total=len(examples))
    expect(page.locator("#practice-body h2")).to_have_text(final)
    expect(page.locator("#practice-body h2")).to_be_focused()


# ---------------------------------------------------------------- accessibility

VIEWS = ["check", "xray", "playbooks", "help", "practice", "about"]


AXE_UNSUPPORTED = (
    "axe-core crashes Playwright's Firefox page under pytest (not reproducible outside it); "
    "accessibility scans run in Chromium and WebKit"
)


@pytest.mark.parametrize("theme", ["light", "dark"])
def test_axe_finds_no_violations(page: Page, theme: str):
    if BROWSER == "firefox":
        pytest.skip(AXE_UNSUPPORTED)
    if page.evaluate("document.documentElement.dataset.theme") != theme:
        page.click("#theme-btn")
    analyse(page, SCAM)  # so result, X-Ray and family card are rendered too
    axe = Axe()
    failures = []
    for view in VIEWS:
        page.evaluate(f"location.hash = '#/{view}'")
        expect(page.locator(f"#view-{view}")).to_be_visible()
        page.wait_for_timeout(300)
        results = axe.run(page)
        if results.violations_count:
            failures.append(f"--- {view} ({theme}) ---\n{results.generate_report()}")
    assert not failures, "\n".join(failures)


@pytest.mark.parametrize("theme", ["light", "dark"])
@pytest.mark.parametrize("lang", ["hi", "mr"])
def test_axe_finds_no_violations_in_hindi_and_marathi(page: Page, lang: str, theme: str):
    if BROWSER == "firefox":
        pytest.skip(AXE_UNSUPPORTED)
    if page.evaluate("document.documentElement.dataset.theme") != theme:
        page.click("#theme-btn")
    page.select_option("#lang-select", lang)
    expect(page.locator("html")).to_have_attribute("lang", lang)
    analyse(page, SCAM)
    axe = Axe()
    failures = []
    for view in VIEWS:
        page.evaluate(f"location.hash = '#/{view}'")
        expect(page.locator(f"#view-{view}")).to_be_visible()
        page.wait_for_timeout(300)
        results = axe.run(page)
        if results.violations_count:
            failures.append(f"--- {view} ({lang}) ---\n{results.generate_report()}")
    assert not failures, "\n".join(failures)


@pytest.mark.parametrize(("width", "zoom"), [(320, 1), (640, 2)])  # 1280 px at 200% zoom lays out like 640 px
def test_reflows_without_horizontal_scroll(browser, base_url: str, width: int, zoom: int):
    context = browser.new_context(viewport={"width": width, "height": 800}, device_scale_factor=zoom)
    pg = context.new_page()
    pg.goto(f"{base_url}/#/check")
    expect(pg.locator("#examples li").first).to_be_visible()
    analyse(pg, SCAM)
    for view in VIEWS:
        pg.evaluate(f"location.hash = '#/{view}'")
        expect(pg.locator(f"#view-{view}")).to_be_visible()
        overflow = pg.evaluate("document.documentElement.scrollWidth - document.documentElement.clientWidth")
        assert overflow <= 0, f"{view} scrolls sideways by {overflow}px at {width}px"
    context.close()


def test_gauge_and_chart_have_text_equivalents(page: Page):
    analyse(page, SCAM)
    label = page.locator("#result .gauge").get_attribute("aria-label")
    assert label and page.locator("#result .gauge text.score").text_content() in label
    page.evaluate("location.hash = '#/xray'")
    chart = page.locator("#xray-body svg.waterfall")
    expect(chart).to_have_attribute("role", "img")
    assert page.locator("#xray-body table tbody tr").count() >= 3  # the full ledger as a table
    # Verdicts are never shown by colour alone: the band carries an icon and a text label.
    page.evaluate("location.hash = '#/check'")
    band = page.locator("#result .band").first
    assert band.locator("svg, .icon").count() >= 1 and band.inner_text().strip()


def test_each_tab_script_loads_only_when_its_tab_first_opens(browser, base_url: str):
    if BROWSER == "firefox":  # every tab still renders in Firefox (the axe/flow tests open them all)
        pytest.skip("Playwright's Firefox does not report dynamically imported module requests to routes")
    context = browser.new_context(service_workers="block")
    fetched: list[str] = []

    def record(route):
        fetched.append(route.request.url)
        route.continue_()

    context.route("**/js/**", record)  # sees every script request, in every engine
    pg = context.new_page()
    pg.goto(f"{base_url}/#/check")
    expect(pg.locator("#side .res-list")).to_be_visible()
    assert not [u for u in fetched if "/js/tabs/" in u or "/js/xray.js" in u]  # nothing lazy at boot
    for view, script in (("about", "tabs/about.js"), ("playbooks", "tabs/playbooks.js"), ("xray", "xray.js")):
        pg.goto(f"{base_url}/#/{view}")
        expect(pg.locator(f'[data-view="{view}"] h1')).to_be_visible()
        hits = [u for u in fetched if f"/js/{script}" in u]
        assert len(hits) == 1 and "?v=" in hits[0], (view, hits)
    context.close()

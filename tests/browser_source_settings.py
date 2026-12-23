"""Real localhost browser smoke: source strategy forms, modal help, lock, and persistence."""
from pathlib import Path
import tempfile

from playwright.sync_api import sync_playwright, expect
from test_source_settings import launch

ROOT=Path(__file__).resolve().parents[1]
with tempfile.TemporaryDirectory() as home, launch(Path(home)) as request, sync_playwright() as pl:
    browser=pl.chromium.launch(headless=True,args=["--no-sandbox"])
    page=browser.new_page(viewport={"width":1250,"height":900})
    errors=[]
    page.on("pageerror",lambda e:errors.append(str(e)))
    page.goto(request.base,wait_until="load")
    page.locator('[data-view="settings"]').click()
    page.locator('[data-settings-tab="sources"]').click()
    expect(page.locator("#sourceEditLock")).to_be_visible()
    assert page.locator('[data-source-card]').count()==14
    yakup=page.locator('[data-source-card="yakup"]')
    assert not yakup.evaluate("el=>el.open")
    yakup.locator("summary").first.click()
    expect(yakup.locator('[data-source-field="pagination"]')).to_be_disabled()
    expect(yakup.locator('[data-source-field="pagination"]')).to_have_value("offset_num_start")
    expect(yakup.locator('[data-source-field="offset_step"]')).to_have_value("16")
    expect(yakup.locator('[data-source-sequence]')).to_contain_text("0 → 16 → 32 → 48")
    # Match the collection progress help icon and keep it beside each compact select.
    reference = page.locator("#collectionHelpBtn")
    ref_style = reference.evaluate("el=>({width:getComputedStyle(el).width,height:getComputedStyle(el).height,radius:getComputedStyle(el).borderRadius})")
    for field in ("parse", "pagination", "date_strategy"):
        select = yakup.locator(f'[data-source-field="{field}"]')
        help_btn = yakup.locator(f'[data-source-help="{field}"]')
        combo_box, help_box = select.bounding_box(), help_btn.bounding_box()
        assert combo_box["width"] <= 240, (field, combo_box)
        assert abs((combo_box["y"]+combo_box["height"]/2)-(help_box["y"]+help_box["height"]/2)) <= 2
        assert 0 <= help_box["x"]-(combo_box["x"]+combo_box["width"]) <= 12
        assert help_btn.evaluate("el=>({width:getComputedStyle(el).width,height:getComputedStyle(el).height,radius:getComputedStyle(el).borderRadius})") == ref_style
    yakup.locator('[data-source-help="pagination"]').click()
    expect(page.locator("#sourceStrategyHelp")).to_be_visible()
    expect(page.locator("#sourceStrategyHelpList .selected")).to_contain_text("오프셋")
    expect(page.locator("#sourceStrategyHelpList")).to_contain_text("num_start")
    page.keyboard.press("Escape")
    expect(page.locator("#sourceStrategyHelp")).not_to_be_visible()
    page.locator("#sourceEditLock").click()
    expect(page.locator("#sourcePinConfirmRow")).to_be_visible()
    test_pin="4269"
    page.locator("#sourcePin").fill(test_pin)
    page.locator("#sourcePinConfirm").fill(test_pin)
    page.locator("#sourcePinSubmit").click()
    expect(yakup.locator('[data-source-field="pagination"]')).to_be_enabled()
    expect(page.locator("#sourcePinDialog")).not_to_be_visible()
    yakup.locator(".source-advanced summary").click()
    expect(yakup.locator('[data-source-field="read_timeout"]')).to_have_value("15")
    timing_boxes = [yakup.locator(f'[data-source-field="{field}"]').bounding_box()
                    for field in ("read_timeout", "first_page_timeout", "page_delay")]
    assert max(box["y"] for box in timing_boxes)-min(box["y"] for box in timing_boxes) <= 2
    assert timing_boxes[0]["x"] < timing_boxes[1]["x"] < timing_boxes[2]["x"]
    delete_box = yakup.locator("[data-source-delete]").bounding_box()
    save_box = yakup.locator("[data-source-save]").bounding_box()
    actions_box = yakup.locator(".source-row-actions").bounding_box()
    assert abs(delete_box["y"]-save_box["y"]) <= 2
    assert abs(save_box["x"]+save_box["width"]-(actions_box["x"]+actions_box["width"])) <= 2
    assert 0 <= save_box["x"]-(delete_box["x"]+delete_box["width"]) <= 12

    yakup.locator('[data-source-field="offset_step"]').fill("24")
    yakup.locator('[data-source-field="page_delay"]').fill("0.5")
    expect(yakup.locator('[data-source-sequence]')).to_contain_text("0 → 24 → 48 → 72")
    yakup.locator("[data-source-save]").click()
    expect(page.locator("#sourceUrlStatus")).to_contain_text("저장했습니다")
    expect(yakup.locator('[data-source-field="offset_step"]')).to_have_value("24")
    cfg=request("GET","/api/settings")[1]
    assert next(s for s in cfg["sources"] if s["key"]=="yakup")["page_delay"]==0.5
    new=page.locator('[data-source-card="__new__"]')
    new.locator("summary").first.click()
    expect(new.locator('[data-source-field="label"]')).to_have_attribute("placeholder","예: 의료 전문 뉴스")
    expect(new.locator('[data-source-field="url"]')).to_have_value("")
    new.locator('[data-source-field="label"]').fill("신규 검증 소스")
    new.locator('[data-source-field="url"]').fill("https://example.org/news")
    new.locator('[data-source-field="date_strategy"]').select_option("dedicated_list_date")
    expect(new.locator('[data-source-field="date_selector"]')).to_have_attribute("placeholder",".published-at")
    new.locator('[data-source-field="date_selector"]').fill(".published")
    page.once("dialog",lambda d:d.accept())
    page.locator("#addSource").click()
    expect(page.locator("#sourceUrlStatus")).to_contain_text("저장했습니다")
    expect(page.locator(".source-name").filter(has_text="신규 검증 소스")).to_be_visible()
    assert any(s["label"]=="신규 검증 소스" for s in request("GET","/api/settings")[1]["sources"])
    page.locator("#sourceEditLock").click()
    expect(page.locator("#sourcePinConfirmRow")).not_to_be_visible()
    page.locator("#sourcePin").fill(test_pin)
    page.locator("#sourcePinSubmit").click()
    expect(yakup.locator('[data-source-field="pagination"]')).to_be_disabled()
    expect(page.locator("#sourcePinDialog")).not_to_be_visible()
    page.screenshot(path=str(ROOT/"output/source_settings_desktop.png"),full_page=True)
    # Mobile keeps strategy forms visible without overflow.
    page.set_viewport_size({"width":390,"height":844})
    page.screenshot(path=str(ROOT/"output/source_settings_mobile.png"),full_page=True)
    assert page.evaluate("document.documentElement.scrollWidth<=window.innerWidth")
    assert not errors,errors
    browser.close()
print("SOURCE SETTINGS BROWSER PASS: lock, help modal, strategy edit, custom examples, persistence, responsive")

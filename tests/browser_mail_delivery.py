"""Browser end-to-end recipient CRUD/CSV/test/newsletter history; fake provider only."""

import tempfile
from pathlib import Path

from playwright.sync_api import expect, sync_playwright
from test_mail_http import launch_mail

ROOT = Path(__file__).resolve().parents[1]
with (
    tempfile.TemporaryDirectory() as home,
    launch_mail(Path(home)) as (request, calls, path),
    sync_playwright() as pl,
):
    browser = pl.chromium.launch(headless=True, args=["--no-sandbox"])
    page = browser.new_page(viewport={"width": 1280, "height": 900})
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.goto(request.base, wait_until="load")
    page.locator('[data-view="settings"]').click()
    page.locator('[data-settings-tab="recipients"]').click()
    page.locator("#recipientAddRow").click()
    page.locator("#recipientEmail").fill("individual@example.org")
    page.locator("#recipientName").fill("샘플 담당자")
    page.locator("#recipientCompany").fill("샘플 회사")
    page.locator("#recipientSave").click()
    expect(page.locator("#recipientRows")).to_contain_text("individual@example.org")
    page.locator("#recipientCsvFile").set_input_files(
        {
            "name": "recipients.csv",
            "mimeType": "text/csv",
            "buffer": b"email,name,company\nexample@example.org,Example,Test\nindividual@example.org,Duplicate,Test\ninvalid,Invalid,Test\n",
        }
    )
    page.locator("#recipientCsvPreview").click()
    expect(page.locator("#recipientCsvSummary")).to_contain_text("신규 1")
    expect(page.locator("#recipientCsvSummary")).to_contain_text("중복 1")
    expect(page.locator("#recipientCsvSummary")).to_contain_text("오류 1")
    page.locator("#recipientCsvImport").click()
    expect(page.locator("#recipientRows")).to_contain_text("example@example.org")
    page.evaluate("window.scrollTo(0,0)")
    page.screenshot(
        path=str(ROOT / "output/mail_recipients_desktop.png"), full_page=True
    )
    page.once("dialog", lambda d: d.accept())
    page.locator("#recipientRows tr").filter(
        has_text="example@example.org"
    ).get_by_role("button", name="삭제(제외)").click()
    expect(
        page.locator("#recipientRows tr").filter(has_text="example@example.org")
    ).to_contain_text("제외됨")
    page.locator('[data-settings-tab="directsend"]').click()
    expect(page.locator("#dsTestSend")).to_be_enabled()
    page.locator("#dsTestReceiver").fill("self-test@example.org")
    page.locator("#dsTestSend").click()
    expect(page.locator("#mailReviewSubject")).to_contain_text("연동 테스트")
    expect(page.locator("#mailSubmit")).to_be_disabled()
    assert calls == []
    page.locator("#mailAck").check()
    page.locator("#mailSubmit").click()
    expect(page.locator("#mailDialogStatus")).to_contain_text("접수되었습니다")
    assert len(calls) == 1
    page.locator("#mailClose").click()
    expect(page.locator("#mailHistoryRows")).to_contain_text("테스트")
    expect(page.locator("#mailHistoryRows")).to_contain_text("미반환")
    page.locator('[data-view="preview"]').click()
    expect(page.locator("#newsletterSend")).to_be_enabled()
    page.locator("#newsletterSend").click()
    expect(page.locator("#mailTargetRows")).to_contain_text("individual@example.org")
    expect(page.locator("#mailTargetRows")).not_to_contain_text("example@example.org")
    page.locator("#mailSelectAll").click()
    page.locator("#mailPreviewButton").click()
    expect(page.locator("#mailReviewCount")).to_have_text("1명")
    expect(page.locator("#mailReviewSubject")).to_contain_text("901")
    expect(page.locator("#mailSubmit")).to_be_disabled()
    page.screenshot(path=str(ROOT / "output/mail_preview_desktop.png"))
    page.locator("#mailAck").check()
    page.locator("#mailSubmit").click()
    expect(page.locator("#mailDialogStatus")).to_contain_text("접수되었습니다")
    assert len(calls) == 2
    assert calls[1]["receiver"] == [
        {"email": "individual@example.org", "name": "샘플 담당자"}
    ]
    page.locator("#mailClose").click()
    page.locator('[data-view="settings"]').click()
    page.locator('[data-settings-tab="directsend"]').click()
    expect(page.locator("#mailHistoryRows")).to_contain_text("정식 발송")
    expect(page.locator("#mailHistoryRows")).to_contain_text("배달 미확인")
    page.locator("#mailHistoryRows tr").filter(has_text="정식 발송").locator(
        "summary"
    ).click()
    expect(page.locator("#mailHistoryRows")).to_contain_text("individual@example.org")
    page.evaluate("window.scrollTo(0,0)")
    page.screenshot(path=str(ROOT / "output/mail_history_desktop.png"), full_page=True)
    page.set_viewport_size({"width": 390, "height": 844})
    assert page.evaluate("document.documentElement.scrollWidth<=window.innerWidth")
    page.evaluate("window.scrollTo(0,0)")
    page.screenshot(path=str(ROOT / "output/mail_history_mobile.png"), full_page=True)
    assert not errors, errors
    browser.close()
print(
    "MAIL BROWSER PASS: CSV, exclusion, saved test settings, preview, test send, confirmed newsletter send, history; fake transport only"
)

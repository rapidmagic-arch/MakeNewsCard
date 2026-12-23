"""Large list UI: 1,200 local recipients, 250 history entries, no provider calls."""

import tempfile
from pathlib import Path

from playwright.sync_api import expect, sync_playwright
from test_mail_http import launch_mail

from meditip.core.db import connect, utcnow

ROOT = Path(__file__).resolve().parents[1]
with (
    tempfile.TemporaryDirectory() as home,
    launch_mail(Path(home)) as (req, calls, path),
    sync_playwright() as pl,
):
    now = utcnow()
    with connect(path) as con:
        con.executemany(
            "INSERT INTO mail_recipients(email,email_key,name,company,active,created_at,updated_at) VALUES(?,?,?,?,1,?,?)",
            [
                (
                    f"user{i:04}@example.org",
                    f"user{i:04}@example.org",
                    f"이름{i:04}",
                    "샘플",
                    now,
                    now,
                )
                for i in range(1200)
            ],
        )
        con.executemany(
            "INSERT INTO mail_requests(mode,subject,sender,body_sha256,preview_hash,status,created_at) VALUES(?,?,?,?,?,?,?)",
            [
                (
                    "test",
                    f"기록 {i:03}",
                    "sender@example.org",
                    "hash",
                    f"hash-{i}",
                    "accepted",
                    now,
                )
                for i in range(250)
            ],
        )
        con.executemany(
            "INSERT INTO mail_targets(request_id,email,email_key) VALUES(?,?,?)",
            [
                (1, f"user{i:04}@example.org", f"user{i:04}@example.org")
                for i in range(1200)
            ],
        )
    browser = pl.chromium.launch(headless=True, args=["--no-sandbox"])
    page = browser.new_page(viewport={"width": 1280, "height": 900})
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.goto(req.base, wait_until="load")
    page.locator('[data-view="settings"]').click()
    page.locator('[data-settings-tab="recipients"]').click()
    expect(page.locator("#recipientRows tr")).to_have_count(50)
    expect(page.locator("#recipientPager")).to_contain_text("1,200")
    page.locator("#recipientPager [data-mail-page=next]").click()
    expect(page.locator("#recipientRows tr").first).to_contain_text(
        "user0050@example.org"
    )
    page.locator("#recipientSearch").fill("user1199")
    expect(page.locator("#recipientRows tr")).to_have_count(1)
    expect(page.locator("#recipientRows")).to_contain_text("user1199@example.org")
    page.locator("#recipientSearch").fill("")
    expect(page.locator("#recipientRows tr")).to_have_count(50)
    page.locator("#recipientAddRow").click()
    expect(page.locator("#recipientEditorRow")).to_be_visible()
    page.locator("#recipientEmail").fill("new@example.org")
    page.locator("#recipientSave").click()
    expect(page.locator("#recipientRows")).to_contain_text("new@example.org")
    expect(page.locator("#recipientEditorRow")).not_to_be_visible()
    page.locator("#recipientCsvDrop").evaluate(
        """(el, csv) => {
        const dt = new DataTransfer();
        dt.items.add(new File([csv], 'drag.csv', {type:'text/csv'}));
        el.dispatchEvent(new DragEvent('drop',{bubbles:true,dataTransfer:dt}));
        }""",
        "email,name,company\nnew@example.org,Duplicate,X\nadded@example.org,New,X\n",
    )
    expect(page.locator("#recipientCsvFilename")).to_contain_text("drag.csv")
    page.locator("#recipientCsvPreview").click()
    expect(page.locator("#recipientCsvSummary")).to_contain_text("중복 1")
    expect(page.locator("#recipientCsvSummary")).to_contain_text("신규 1")
    page.locator("#recipientCsvImport").click()
    expect(page.locator("#recipientRows")).to_contain_text("added@example.org")
    page.evaluate("window.scrollTo(0,0)")
    page.screenshot(path=str(ROOT / "output/mail_recipient_paging.png"), full_page=True)
    page.locator('[data-settings-tab="directsend"]').click()
    expect(page.locator("#mailHistoryRows tr")).to_have_count(50)
    expect(page.locator("#mailHistoryPager")).to_contain_text("250")
    page.locator("#mailHistorySearch").fill("기록 000")
    expect(page.locator("#mailHistoryRows tr")).to_have_count(1)
    expect(page.locator("#mailHistoryRows")).to_contain_text("기록 000")
    page.locator("#mailHistoryRows details summary").click()
    expect(page.locator("#mailHistoryRows .mail-target-list li")).to_have_count(50)
    page.locator("#mailHistoryRows .mail-detail-pager [data-mail-page=next]").click()
    expect(page.locator("#mailHistoryRows .mail-target-list li").first).to_contain_text(
        "user0050@example.org"
    )
    page.locator('[data-view="preview"]').click()
    page.locator("#newsletterSend").click()
    expect(page.locator("#mailTargetRows tr")).to_have_count(50)
    page.locator("#mailTargetRows input[type=checkbox]").first.check()
    page.locator("#mailTargetPager [data-mail-page=next]").click()
    expect(page.locator("#mailTargetRows tr").first).to_contain_text(
        "user0048@example.org"
    )
    page.locator("#mailTargetRows input[type=checkbox]").first.check()
    expect(page.locator("#mailSelectedCount")).to_contain_text("2명")
    page.locator("#mailTargetSearch").fill("user1199")
    expect(page.locator("#mailTargetRows tr")).to_have_count(1)
    page.locator("#mailSelectAll").click()
    expect(page.locator("#mailSelectedCount")).to_contain_text("3명")
    page.locator("#mailPreviewButton").click()
    expect(page.locator("#mailReviewCount")).to_have_text("3명")
    page.locator("#mailBack").click()
    page.locator("#mailClearSelection").click()
    page.locator("#mailTargetSearch").fill("")
    expect(page.locator("#mailTargetRows tr")).to_have_count(50)
    page.locator("#mailSelectAll").click()
    expect(page.locator("#mailSelectedCount")).to_contain_text("1202명")
    page.locator("#mailPreviewButton").click()
    expect(page.locator("#mailReviewCount")).to_have_text("1202명")
    page.locator("#mailReview details summary").click()
    expect(page.locator("#mailReviewTargets p")).to_have_count(50)
    assert calls == []
    assert not errors, errors
    browser.close()
print(
    "MAIL PAGING PASS: 1200 recipients, inline row, drag/drop CSV, 250 history rows, lazy details, cross-page selection"
)

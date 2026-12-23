"""Large-list search and paging: only requested rows returned."""

from types import SimpleNamespace

from meditip.core.db import connect, setup, utcnow
from meditip.settings.api import route_post_mail_history, route_post_mail_recipients


class Response:
    def _json(self, data, status=200):
        self.data = data


def test_large_mail_recipient_pages(tmp_path):
    db = tmp_path / "mail.db"
    with connect(db) as con:
        setup(con)
        now = utcnow()
        con.executemany(
            "INSERT INTO mail_recipients(email,email_key,name,company,active,created_at,updated_at) VALUES (?,?,?,?,?,?,?)",
            [
                (
                    f"user{i:04}@example.org",
                    f"user{i:04}@example.org",
                    f"이름{i:04}",
                    "A" if i < 1100 else "B",
                    i < 1190,
                    now,
                    now,
                )
                for i in range(1200)
            ],
        )
    ctx = SimpleNamespace(db_path=db)
    result = Response()
    route_post_mail_recipients(result, ctx, "", {"page": 2, "page_size": 25})
    assert len(result.data["recipients"]) == 25
    assert result.data["total"] == 1200 and result.data["page"] == 2
    assert result.data["active_count"] == 1190 and result.data["archived_count"] == 10
    assert result.data["recipients"][0]["email"] == "user0025@example.org"
    route_post_mail_recipients(
        result, ctx, "", {"search": "이름119", "status": "archived", "page_size": 25}
    )
    assert result.data["total"] == 10 and len(result.data["recipients"]) == 10
    route_post_mail_recipients(result, ctx, "", {"status": "active", "ids_only": True})
    assert len(result.data["ids"]) == 1190 and "recipients" not in result.data


def test_history_search_goes_beyond_original_200_and_details_are_paged(tmp_path):
    db = tmp_path / "mail.db"
    with connect(db) as con:
        setup(con)
        now = utcnow()
        con.executemany(
            "INSERT INTO mail_requests(mode,subject,sender,body_sha256,preview_hash,status,created_at) VALUES(?,?,?,?,?,?,?)",
            [
                (
                    "test",
                    f"메일 {i:03}",
                    "sender@example.org",
                    "hash",
                    f"hash-{i}",
                    "submitting" if i == 0 else "accepted",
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
    ctx = SimpleNamespace(db_path=db)
    result = Response()
    route_post_mail_history(result, ctx, "", {"page": 10, "page_size": 25})
    assert result.data["total"] == 250 and len(result.data["history"]) == 25
    assert result.data["history"][-1]["id"] == 1
    assert result.data["history"][-1]["recipient_count"] == 1200
    assert "recipients" not in result.data["history"][-1]
    route_post_mail_history(
        result, ctx, "", {"search": "메일 000", "status": "unknown"}
    )
    assert result.data["total"] == 1 and result.data["history"][0]["id"] == 1
    route_post_mail_history(
        result, ctx, "", {"request_id": 1, "page": 2, "page_size": 25}
    )
    assert result.data["total"] == 1200 and len(result.data["recipients"]) == 25
    assert result.data["recipients"][0]["email"] == "user0025@example.org"

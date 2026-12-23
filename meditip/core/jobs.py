"""Background collection and AI review jobs; state is isolated per server instance."""

import json
import threading
from datetime import datetime, timezone

import yaml

from meditip.collect.adapters.approval_records import ensure_single_approval_mode, save_live_approval
from meditip.core.db import connect, edition_rows, get_edition, log_run
from meditip.core.edition_state import require_draft
from meditip.core.messages import (
    MessageError,
    error_payload,
    exception_payload,
)
from meditip.review.ai_review import review_payload
from meditip.review.review_groups import with_groups
from meditip.review.editorial_review import import_ai, prepare


class BackgroundJobs:
    def __init__(
        self,
        db_path,
        editorial_path,
        configured,
        edition_id,
        collect_source,
        fetch_approval,
        analyze,
    ):
        self.db_path = db_path
        self.editorial_path = editorial_path
        self.configured = configured
        self.collect_source = collect_source
        self.fetch_approval = fetch_approval
        self.analyze = analyze
        self.lock = threading.Lock()
        self.collection = {
            "state": "idle",
            "results": [],
            "processed": 0,
            "total": 0,
            "current": None,
            "error": None,
            "edition_id": edition_id,
        }
        self.ai = {
            "state": "idle",
            "processed": 0,
            "total": 0,
            "error": None,
            "edition_id": edition_id,
        }

    @staticmethod
    def _timestamp():
        return datetime.now(timezone.utc).isoformat(timespec="seconds")

    def busy_locked(self):
        """Caller holds lock while checking and scheduling a job."""
        return self.collection["state"] == "running" or self.ai["state"] == "running"

    def _start_locked(self, state, initial, worker, args):
        if self.busy_locked():
            raise MessageError("COLLECTION_BUSY")
        previous = state.copy()
        state.clear()
        state.update(initial)
        try:
            threading.Thread(target=worker, args=args, daemon=True).start()
        except RuntimeError:
            state.clear()
            state.update(previous)
            raise

    def start_collection_locked(self, keys, mode, start, end, max_records, edition):
        self._start_locked(
            self.collection,
            {
                "state": "running",
                "results": [],
                "processed": 0,
                "total": len(keys),
                "current": None,
                "error": None,
                "edition_id": edition,
                "started_at": self._timestamp(),
            },
            self.run_collection,
            (list(keys), mode, start, end, max_records, edition),
        )

    def start_approval_locked(self, kind, kinds, edition):
        self._start_locked(
            self.collection,
            {
                "state": "running",
                "approval_kind": kind,
                "results": [],
                "processed": 0,
                "total": len(kinds),
                "current": "official_live_" + kinds[0],
                "error": None,
                "edition_id": edition,
                "started_at": self._timestamp(),
            },
            self.run_approval,
            (list(kinds), edition),
        )

    def start_ai_locked(self, payload, edition):
        self._start_locked(
            self.ai,
            {
                "state": "running",
                "processed": 0,
                "total": len(payload["items"]),
                "edition_id": edition,
                "error": None,
                "started_at": self._timestamp(),
            },
            self.run_ai_review,
            (payload, edition),
        )

    def ai_snapshot(self):
        with self.lock:
            return json.loads(json.dumps(self.ai, ensure_ascii=False))

    def snapshot(self):
        lock = self.lock
        job = self.collection
        with lock:
            return json.loads(json.dumps(job, ensure_ascii=False))

    def run_collection(self, keys, mode, start, end, max_records, edition):
        db_path = self.db_path
        editorial_path = self.editorial_path
        configured = self.configured
        lock = self.lock
        job = self.collection
        collect_source = self.collect_source
        outcome = {"state": "finished"}
        try:
            collected_ids = []
            with lock:
                job["new_edition_links"] = None
            for key in keys:
                spec = configured[key]
                with lock:
                    job["current"] = key
                try:
                    # A separate SQLite connection per job; no connection is shared across threads.
                    with connect(db_path) as con:
                        result = collect_source(
                            con,
                            spec,
                            start,
                            end,
                            mode,
                            max_records=max_records,
                            edition_id=edition,
                        )
                except Exception as exc:
                    failure = exception_payload(
                        exc, context="collection:" + key, fallback="COLLECTION_FAILED"
                    )
                    result = {
                        "source": key,
                        "status": "failed",
                        "pages": 0,
                        "records": 0,
                        "issues": [failure["error"]],
                        "issue_details": [
                            {
                                "code": failure["error_code"],
                                "severity": "warning",
                                "message": failure["error"],
                            }
                        ],
                    }
                    with connect(db_path) as con:
                        log_run(
                            con,
                            key,
                            start,
                            end,
                            "failed",
                            0,
                            0,
                            {
                                "mode": mode,
                                "issues": result["issues"],
                                "issue_details": result["issue_details"],
                            },
                            edition_id=edition,
                        )
                # IDs are internal provenance, not browser progress logs.
                collected_ids.extend(result.pop("item_ids", []))
                with lock:
                    job["results"].append(result)
                    job["processed"] += 1
            # Preserve existing manual editorial decisions; prepare updates only rule proposals.
            with connect(db_path) as con:
                rules = yaml.safe_load(editorial_path.read_text(encoding="utf8"))
                before = {x["id"] for x in edition_rows(con, edition)}
                prepare(con, edition, with_groups(con, rules), extra_ids=collected_ids)
                after = {x["id"] for x in edition_rows(con, edition)}
                with lock:
                    job["new_edition_links"] = len(after - before)
        except Exception as exc:
            outcome = {
                "state": "failed",
                **exception_payload(
                    exc, context="collection", fallback="COLLECTION_FAILED"
                ),
            }
        finally:
            with lock:
                job.update(outcome, current=None, finished_at=self._timestamp())

    def run_approval(self, kinds, edition):
        """One progress job; each category succeeds or fails independently."""
        db_path = self.db_path
        editorial_path = self.editorial_path
        lock = self.lock
        job = self.collection
        fetch_approval = self.fetch_approval
        linked = 0
        outcome = {"state": "failed", **error_payload("ALL_APPROVAL_FAILED")}
        try:
            for kind in kinds:
                key = "official_live_" + kind
                with lock:
                    job["current"] = key
                try:
                    with connect(db_path) as con:
                        ed = require_draft(con, edition)
                        ensure_single_approval_mode(con, kind, ed, "live")
                    result = fetch_approval(kind, ed["period_start"], ed["period_end"])
                    with lock, connect(db_path) as con:
                        ed = require_draft(con, edition)
                        before = {x["id"] for x in edition_rows(con, edition)}
                        detail = save_live_approval(con, kind, ed, result)
                        rules = yaml.safe_load(
                            editorial_path.read_text(encoding="utf8")
                        )
                        prepare(con, edition, with_groups(con, rules))
                        after = {x["id"] for x in edition_rows(con, edition)}
                        log_run(
                            con,
                            key,
                            ed["period_start"],
                            ed["period_end"],
                            "success",
                            detail["pages"],
                            detail["records"],
                            {"method": "official_public_list", **detail},
                            edition_id=edition,
                        )
                        linked += len(after - before)
                    source_outcome = {"source": key, "status": "success", **detail}
                except Exception as exc:
                    failure = exception_payload(
                        exc, context="approval:" + key, fallback="SOURCE_LOOKUP_FAILED"
                    )
                    error = failure["error"]
                    with connect(db_path) as con:
                        ed = get_edition(con, edition)
                        log_run(
                            con,
                            key,
                            ed["period_start"],
                            ed["period_end"],
                            "failed",
                            0,
                            0,
                            {"method": "official_public_list", **failure},
                            edition_id=edition,
                        )
                    source_outcome = {
                        "source": key,
                        "status": "failed",
                        "records": 0,
                        "issues": [error],
                        "issue_details": [
                            {
                                "code": failure["error_code"],
                                "severity": "warning",
                                "message": error,
                            }
                        ],
                    }
                with lock:
                    job["results"].append(source_outcome)
                    job["processed"] += 1
                    job["new_edition_links"] = linked
            with lock:
                successes = sum(x["status"] == "success" for x in job["results"])
            outcome = {
                "state": "finished" if successes else "failed",
                "error": None
                if successes
                else error_payload("ALL_APPROVAL_FAILED")["error"],
                "error_code": None if successes else "ALL_APPROVAL_FAILED",
            }
        except Exception as exc:
            outcome = {
                "state": "failed",
                **exception_payload(
                    exc, context="approval", fallback="SOURCE_LOOKUP_FAILED"
                ),
            }
        finally:
            with lock:
                job.update(outcome, current=None, finished_at=self._timestamp())

    def run_ai_review(self, payload, edition):
        db_path = self.db_path
        lock = self.lock
        ai_job = self.ai
        analyze = self.analyze
        outcome = {"state": "failed"}
        try:
            proposal = analyze(payload)
            with connect(db_path) as con:
                if (
                    review_payload(con, edition, [x["id"] for x in payload["items"]])[
                        "input_sha256"
                    ]
                    != payload["input_sha256"]
                ):
                    raise MessageError("AI_SOURCE_CHANGED")
                import_ai(con, edition, proposal)
            outcome = {
                "state": "finished",
                "processed": len(proposal["items"]),
                "result_count": len(proposal["items"]),
            }
        except Exception as exc:
            outcome = {
                "state": "failed",
                **exception_payload(
                    exc, context="ai_review", fallback="AI_REVIEW_FAILED"
                ),
            }
        finally:
            with lock:
                ai_job.update(outcome, finished_at=self._timestamp())

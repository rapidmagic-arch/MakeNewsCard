"""Local source-management edit lock. This is not OS-level authorization."""

import hashlib
import hmac
import re
import secrets
import time

from meditip.core.messages import MessageError

PIN_ITERATIONS = 600_000
MAX_ATTEMPTS = 5
COOLDOWN_SECONDS = 30


def pin_digest(pin, salt):
    return hashlib.pbkdf2_hmac("sha256", pin.encode("ascii"), salt, PIN_ITERATIONS)


class SourceAdminLock:
    """Password hash persists in SQLite; every program start begins locked."""

    def __init__(self):
        self.enabled = False
        self.failed_attempts = 0
        self.retry_after = 0.0

    @staticmethod
    def _record(con):
        return con.execute("SELECT salt,digest FROM source_admin WHERE id=1").fetchone()

    def status(self, con):
        return {"configured": self._record(con) is not None, "enabled": self.enabled}

    def set_state(self, con, obj):
        action = obj.get("action")
        pin = obj.get("pin")
        if not isinstance(pin, str) or not re.fullmatch(r"[0-9]{4,12}", pin):
            raise MessageError("SOURCE_PIN_FORMAT")
        row = self._record(con)
        if action == "setup":
            if row is not None:
                raise MessageError("SOURCE_PIN_ALREADY_SET")
            if pin != obj.get("confirm_pin"):
                raise MessageError("SOURCE_PIN_MISMATCH")
            salt = secrets.token_bytes(16)
            con.execute(
                "INSERT INTO source_admin(id,salt,digest) VALUES(1,?,?)",
                (salt, pin_digest(pin, salt)),
            )
            con.commit()
            self.enabled = True
        elif action == "toggle":
            if row is None:
                raise MessageError("SOURCE_PIN_SETUP_REQUIRED")
            if time.monotonic() < self.retry_after:
                raise MessageError("SOURCE_PIN_COOLDOWN")
            if not hmac.compare_digest(pin_digest(pin, row["salt"]), row["digest"]):
                self.failed_attempts += 1
                if self.failed_attempts >= MAX_ATTEMPTS:
                    self.retry_after = time.monotonic() + COOLDOWN_SECONDS
                    self.failed_attempts = 0
                raise MessageError("SOURCE_PIN_INCORRECT")
            self.failed_attempts = 0
            self.retry_after = 0.0
            self.enabled = not self.enabled
        else:
            raise MessageError("SOURCE_PIN_ACTION_INVALID")
        return self.status(con)

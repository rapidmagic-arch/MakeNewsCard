"""Double-click entry point for packaged Windows users; no installed Python required."""

import argparse
import sys
import threading
import time
import urllib.request
import webbrowser
from datetime import date, timedelta
from pathlib import Path

from meditip.core.app_config import load_project_env, portable_config_paths
from meditip.core.db import connect, ensure_edition, setup
from meditip.core.messages import message
from meditip.core.server import serve

ROOT = Path(__file__).resolve().parent


def portable_root():
    return (
        Path(sys.executable).resolve().parent if getattr(sys, "frozen", False) else ROOT
    )


def launch_browser(port):
    url = f"http://127.0.0.1:{port}/"
    for _ in range(80):
        try:
            with urllib.request.urlopen(url, timeout=1) as response:
                if response.status == 200:
                    webbrowser.open(url)
                    return
        except OSError:
            time.sleep(0.25)


def main():
    parser = argparse.ArgumentParser(description="MakeNewsCard local newsletter editor")
    parser.add_argument("--data-dir", type=Path, default=portable_root())
    parser.add_argument("--port", type=int, default=8765)
    parser.add_argument("--no-browser", action="store_true")
    args = parser.parse_args()
    home = args.data_dir.resolve()
    home.mkdir(parents=True, exist_ok=True)
    load_project_env(home)
    sources_path, editorial_path = portable_config_paths(ROOT, home)
    db = home / "data" / "newsletter.db"
    with connect(db) as con:
        setup(con)
        row = con.execute(
            "SELECT id FROM editions ORDER BY (status='draft') DESC,created_at DESC,id DESC LIMIT 1"
        ).fetchone()
        if row:
            eid = row["id"]
        else:
            today = date.today()
            end = today - timedelta(days=today.weekday() + 1)
            start = end - timedelta(days=6)
            eid = "edition-" + start.isoformat() + "-" + end.isoformat()
            ensure_edition(con, eid, start.isoformat(), end.isoformat())
    print(message("CLI_LOCAL_DATA", path=db), flush=True)
    if not args.no_browser:
        threading.Thread(target=launch_browser, args=(args.port,), daemon=True).start()
    serve(
        db,
        ROOT / "meditip" / "preview" / "templates" / "892_slots_original.html",
        ROOT / "meditip" / "ui" / "editor.html",
        eid,
        args.port,
        sources_path=sources_path,
        editorial_path=editorial_path,
        workspace=home,
    )


if __name__ == "__main__":
    main()

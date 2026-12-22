"""Dependency and state boundary shared by screen routes."""

from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable

from meditip.core.jobs import BackgroundJobs
from meditip.core.managed_files import ManagedFiles
from meditip.settings.source_admin import SourceAdminLock


@dataclass
class ServerContext:
    db_path: Path
    template_path: str
    root: Path
    workspace: Path
    managed: ManagedFiles
    sources_path: Path
    editorial_path: Path
    configured: dict
    active: dict
    jobs: BackgroundJobs
    token: str
    port: int
    editor: str
    editor_js: str
    editor_css: str
    fetch_medicaltimes_detail: Callable
    source_lock: SourceAdminLock = field(default_factory=SourceAdminLock)

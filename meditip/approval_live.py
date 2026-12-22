"""호환 경로: 승인·허가 수집은 collect/approval로 이동했다."""
from meditip.collect.approval import *  # noqa: F401,F403
from meditip.collect.approval import DOMAIN, ROOT, SPECS, approval_url, clean, ensure_single_approval_mode, fetch_approval, import_approval_bytes, import_approval_csv, parse_approval_page, save_live_approval

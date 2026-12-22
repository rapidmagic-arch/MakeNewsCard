"""Source display names: configured label first, historical fallback second."""

import json

from meditip.collect.source_profiles import SOURCE_PROFILES
from meditip.core.messages import message

SPECIAL_LABEL_CODES = {
    "company_manual": "UI_SHARED_065",
    "official_csv_clinical": "UI_SHARED_066",
    "official_csv_treatment": "UI_SHARED_067",
    "official_csv_drug": "UI_SHARED_068",
    "csv_clinical": "UI_SHARED_066",
    "csv_treatment": "UI_SHARED_067",
    "csv_drug": "UI_SHARED_068",
    "official_live_clinical": "UI_SHARED_069",
    "official_live_treatment": "UI_SHARED_070",
    "official_live_drug": "UI_SHARED_071",
}


def fallback_source_labels():
    return {
        **{key: profile[0] for key, profile in SOURCE_PROFILES.items()},
        **{key: message(code) for key, code in SPECIAL_LABEL_CODES.items()},
    }


def source_display_name(row):
    key = row.get("source_key", "")
    try:
        meta = json.loads(row.get("original_metadata") or "{}")
    except (ValueError, TypeError):
        meta = {}
    if not isinstance(meta, dict):
        meta = {}
    if row.get("source_group") == "company" and meta.get("publisher"):
        return meta["publisher"]
    return (
        row.get("source_label")
        or meta.get("source_label")
        or fallback_source_labels().get(key, key)
    )

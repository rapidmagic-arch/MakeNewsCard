"""Safe local persistence for editable source strategies."""

import os
import re
import tempfile
from pathlib import Path
from urllib.parse import urlsplit

import soupsieve
import yaml

from meditip.collect.strategies.pagination import normalize_start_url
from meditip.collect.source_profiles import source_profile, source_specs
from meditip.core.messages import MessageError

STRATEGY_FIELDS = (
    "parse",
    "pagination",
    "date_strategy",
    "page_start",
    "offset_step",
    "date_selector",
    "list_selector",
    "link_selector",
    "read_timeout",
    "first_page_timeout",
    "page_delay",
)


def public_sources(configured):
    return [
        {
            k: spec[k]
            for k in ("key", "group", "url", "label", "method", *STRATEGY_FIELDS)
            if k in spec
        }
        for spec in configured.values()
    ]


def _validate_url(value):
    if (
        not isinstance(value, str)
        or len(value) > 3000
        or any(ord(c) < 32 for c in value)
    ):
        raise MessageError("SOURCE_URL_INVALID")
    value = value.strip()
    try:
        parsed = urlsplit(value)
        if (
            parsed.scheme != "https"
            or not parsed.hostname
            or parsed.username
            or parsed.password
        ):
            raise MessageError("SOURCE_URL_INVALID")
        _ = parsed.port
    except ValueError as exc:
        raise MessageError("SOURCE_URL_INVALID") from exc
    return value


def _strategy_values(row, obj):
    spec = {**row, **{k: obj[k] for k in STRATEGY_FIELDS if k in obj}}
    for key in ("parse", "pagination", "date_strategy"):
        if key in obj and (not isinstance(obj[key], str) or not obj[key]):
            raise MessageError("SOURCE_STRATEGY_INVALID")
    # Discard irrelevant parameters after switching strategy rather than applying stale values.
    if spec.get("pagination") != "page_param":
        spec.pop("page_start", None)
    if spec.get("pagination") != "offset_num_start":
        spec.pop("offset_step", None)
    if spec.get("date_strategy") != "dedicated_list_date":
        spec.pop("date_selector", None)
    profile = source_profile(spec)
    if profile.get("date_selector"):
        try:
            if len(profile["date_selector"]) > 200:
                raise ValueError("selector too long")
            soupsieve.compile(profile["date_selector"])
        except (ValueError, soupsieve.SelectorSyntaxError) as exc:
            raise MessageError("SOURCE_STRATEGY_INVALID") from exc
    for key in STRATEGY_FIELDS:
        if key in profile:
            row[key] = profile[key]
        else:
            row.pop(key, None)
    # A saved offset URL always starts at 0; preserve the other query parameters.
    if profile["pagination"] == "offset_num_start" or (
        profile["pagination"] == "page_param" and "page_start" in profile
    ):
        row["url"] = normalize_start_url(row["url"], profile=profile)


def _read_config(path):
    try:
        config = yaml.safe_load(Path(path).read_text(encoding="utf8"))
        groups = {
            "mfds": config["sources"]["mfds"]["boards"],
            "industry": config["sources"]["industry"]["media"],
        }
        if not all(isinstance(v, list) for v in groups.values()):
            raise ValueError("invalid source collection")
    except (KeyError, TypeError, ValueError, yaml.YAMLError) as exc:
        raise MessageError("SOURCE_CONFIG_INVALID") from exc
    return config, groups


def _write_config(path, config, configured):
    # Validate the whole document before replacing the active source configuration.
    refreshed = {s["key"]: s for s in source_specs(config)}
    path = Path(path)
    fd, name = tempfile.mkstemp(prefix=".sources-", suffix=".yaml", dir=path.parent)
    tmp = Path(name)
    try:
        with os.fdopen(fd, "w", encoding="utf8", newline="\n") as handle:
            yaml.safe_dump(config, handle, allow_unicode=True, sort_keys=False)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(tmp, path)
    finally:
        if tmp.exists():
            tmp.unlink()
    configured.clear()
    configured.update(refreshed)
    return public_sources(configured)


def save_source(path, configured, obj):
    key = obj.get("key")
    if not isinstance(key, str) or key not in configured:
        raise MessageError("SOURCE_UNKNOWN")
    config, groups = _read_config(path)
    candidates = [
        row for row in groups[configured[key]["group"]] if row.get("key") == key
    ]
    if len(candidates) != 1:
        raise MessageError("SOURCE_CONFIG_MISSING")
    row = candidates[0]
    row["url"] = _validate_url(obj.get("url"))
    _strategy_values(
        row,
        {
            **{k: configured[key][k] for k in STRATEGY_FIELDS if k in configured[key]},
            **obj,
        },
    )
    return _write_config(path, config, configured)


def add_source(path, configured, obj):
    name, group = obj.get("name"), obj.get("group")
    if (
        group not in ("mfds", "industry")
        or not isinstance(name, str)
        or not name.strip()
        or len(name.strip()) > 60
        or any(ord(c) < 32 for c in name)
    ):
        raise MessageError("SOURCE_FIELDS_INVALID")
    url = _validate_url(obj.get("url"))
    if any(v["url"] == url for v in configured.values()):
        raise MessageError("SOURCE_DUPLICATED")
    base = "custom_" + re.sub(r"[^a-z0-9]+", "_", urlsplit(url).hostname.lower()).strip(
        "_"
    )
    key = base
    seq = 2
    while key in configured:
        key = f"{base}_{seq}"
        seq += 1
    config, groups = _read_config(path)
    row = {"key": key, "label": name.strip(), "url": url}
    if group == "mfds":
        row["html_section"] = "mfds.notices"
    else:
        row["rights_check_required"] = True
    defaults = source_profile({**row, "group": group})
    row.update({k: defaults[k] for k in STRATEGY_FIELDS if k in defaults})
    _strategy_values(row, obj)
    if any(v["url"] == row["url"] for v in configured.values()):
        raise MessageError("SOURCE_DUPLICATED")
    groups[group].append(row)
    return _write_config(path, config, configured)


def delete_source(path, configured, obj):
    key = obj.get("key")
    if not isinstance(key, str) or key not in configured:
        raise MessageError("SOURCE_DELETE_MISSING")
    config, groups = _read_config(path)
    rows = groups[configured[key]["group"]]
    matches = [r for r in rows if r.get("key") == key]
    if len(matches) != 1:
        raise MessageError("SOURCE_CONFIG_MISSING")
    rows.remove(matches[0])
    return _write_config(path, config, configured)

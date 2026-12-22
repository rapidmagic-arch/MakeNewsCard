"""Source metadata quality, separate from editorial decisions."""
import re

_RANK_PREFIX=re.compile(r'^\s*(\d{1,2})\s+(\S.*)$')
_RANK_UNITS=('년','월','일','개','명','건','차','위','배','억','만','원','가지','개월','주','시간','분','초','품목','종','곳','대','호','%')

def strip_rank_prefix(title):
    """Remove a list ranking number mixed into a headline (e.g. '4 [2026년 결산] ...').

    Genuine titles starting with a number are kept: four-digit years do not
    match, and a number followed by a unit word (3 개월, 5 가지) is left alone.
    """
    text=str(title or '')
    m=_RANK_PREFIX.match(text)
    if not m:return text
    rank,rest=int(m.group(1)),m.group(2).strip()
    if rank>30 or len(rest)<8 or rest[0].isdigit():return text
    if rest.startswith(_RANK_UNITS):return text
    return rest

def title_needs_review(row):
    r=dict(row)
    title=r.get('title') or ''
    if r.get('verification')=='needs_title_review' or not title.strip() or len(title)>190:
        return True
    if r.get('source_key')=='medicaltimes':
        return bool(re.search(r'\[\s*메디칼타임즈\s*=|\[제목 확인 필요\]|20\d{2}-\d{2}-\d{2}\s+\d{2}:\d{2}:\d{2}',title))
    return False

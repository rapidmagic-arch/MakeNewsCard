"""Local operator supplied company news. No automatic source verification."""
from datetime import date
from urllib.parse import urlsplit
from .db import save_item, edition_rows, canonical_url
from .workflow import require_draft
from .edition import prepare

def register_company(con,edition_id,payload,config=None):
    ed=require_draft(con,edition_id)
    def field(key,limit,required=True):
        value=payload.get(key,'')
        if not isinstance(value,str) or len(value.strip())>limit or (required and not value.strip()):
            raise ValueError('Invalid company news '+key)
        return value.strip()
    # Operator-supplied news: only title and a usable URL are required.
    # Publisher, date and summary are optional, and the date is not limited
    # to the edition period.
    try:
        title=field('title',500)
    except ValueError:
        raise ValueError('기사 제목을 입력해 주세요.')
    try:
        url=canonical_url(field('url',2000))
    except ValueError:
        raise ValueError('원문 URL을 http(s) 주소로 입력해 주세요.')
    parsed=urlsplit(url)
    if not parsed.hostname or parsed.username or parsed.password:
        raise ValueError('원문 URL을 http(s) 주소로 입력해 주세요.')
    publisher=field('publisher',100,False)
    published=field('published_at',10,False) or None
    if published:
        try:
            valid=date.fromisoformat(published).isoformat()==published
        except ValueError:
            valid=False
        if not valid:
            raise ValueError('기사 날짜 형식을 확인해 주세요.')
    summary=field('summary',2000,False)
    previous=next((x for x in edition_rows(con,edition_id) if x['source_group'] in ('company','industry') and x['url']==url),None)
    if previous:
        raise ValueError('현재 회차에 이미 등록된 기사입니다. 기사 상세 편집에서 메디팁 주요 소식으로 선정하세요.')
    if con.execute("SELECT 1 FROM items WHERE source_group='company' AND url=?",(url,)).fetchone():
        raise ValueError('이미 등록된 회사 소식 URL입니다. 기존 원본을 확인하세요.')
    iid=save_item(con,{'source_key':'company_manual','source_group':'company','section':'company.news',
        'url':url,'title':title,'published_at':published,'summary_source':summary,
        'verification':'operator_provided','original_metadata':{'publisher':publisher}})
    # Manual registration belongs to this edition even when its date is
    # outside the collection period (or absent), so seed its decision row
    # directly instead of relying on prepare()'s period filter.
    con.execute('INSERT OR IGNORE INTO decisions (edition_id,item_id,include_detail) VALUES (?,?,1)',
                (edition_id,iid))
    con.commit()
    prepare(con,edition_id,config)
    return iid

def company_rows(rows):
    return sorted((r for r in rows if r['source_group']=='company' or r.get('company_selected')),
                  key=lambda r:(r.get('company_rank') if r.get('company_rank') is not None else 999999,r['id']))

def company_output_rows(rows):
    return [r for r in company_rows(rows) if (r['include_detail'] if r['source_group']=='company' else r.get('company_selected'))]

def set_company_order(con,edition_id,ids):
    require_draft(con,edition_id)
    expected={r['id'] for r in company_rows(edition_rows(con,edition_id))}
    if not isinstance(ids,list) or any(not isinstance(x,str) for x in ids) or len(ids)!=len(expected) or set(ids)!=expected:
        raise ValueError('회사 소식 순서가 현재 회차와 일치하지 않습니다.')
    for rank,iid in enumerate(ids,1):
        con.execute('UPDATE decisions SET company_rank=? WHERE edition_id=? AND item_id=?',(rank,edition_id,iid))
    con.commit()

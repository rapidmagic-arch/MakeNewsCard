"""Read-only official public approval tables; no login, no hidden endpoints."""
import hashlib
import json
import re
from collections import Counter
from urllib.parse import urlencode, urljoin, urlsplit, parse_qs
from bs4 import BeautifulSoup
import requests
from meditip.collect.common import get, norm_date
from meditip.core.db import log_run, save_item
from meditip.collect.source_links import approval_search_url

DOMAIN='nedrug.mfds.go.kr'
ROOT='https://'+DOMAIN
SPECS={
    'clinical':('/searchClinic', ('approvalDtStart','approvalDtEnd'), {'searchYn':'true','searchType':'ST3'},
                ('순번','진행현황','의뢰자','제품명','임상시험 제목','임상시험 단계','개발지역','실시기관','승인일'), '임상시험 제목','승인일','clinical.approval'),
    'treatment':('/pbp/CCBBQ01/getList', ('approvalDtStart','approvalDtEnd'), {},
                 ('순번','구분','신청인','승인일자','제품명','성분명','대상질환명'),'제품명','승인일자','clinical.treatment'),
    'drug':('/pbp/CCBAE01/getItemPermitIntro', ('sPermitDateStart','sPermitDateEnd'), {'sDateGb':'date'},
            ('순번','제품명','업체명','허가일자','취소/취하일자','전문/일반'),'제품명','허가일자','drug.approvals'),
}
LABELS={'clinical':'임상시험 승인','treatment':'치료목적 사용승인','drug':'의약품 허가'}
MAX_PAGES=100

def approval_url(kind,start,end,page=1):
    if kind not in SPECS:raise ValueError('Unknown approval category')
    return approval_search_url(kind,start,end,page=page)

def clean(node):
    return ' '.join(node.get_text(' ',strip=True).split())

def parse_approval_page(content,kind,start,end):
    path,dates,params,headers,title_field,date_field,section=SPECS[kind]
    soup=BeautifulSoup(content,'html.parser')
    form=soup.select_one('#searchForm')
    if form is None:raise ValueError('공식 조회 폼을 찾지 못했습니다.')
    for key,value in zip(dates,(start,end)):
        field=form.find('input',attrs={'name':key})
        if field is None or norm_date(field.get('value',''))!=value:
            raise ValueError('공식 사이트가 요청한 날짜 조건을 반환하지 않았습니다.')
    totals={int(x.replace(',','')) for x in re.findall(r'총\s*([\d,]+)\s*건',clean(soup))}
    if len(totals)!=1:raise ValueError('공식 조회 총 건수를 검증할 수 없습니다.')
    total=totals.pop()
    table=None
    for candidate in soup.select('table'):
        head=candidate.select_one('thead')
        if head is None:continue
        fields=tuple(clean(x) for x in head.select('th'))
        if fields==headers:
            if table is not None:raise ValueError('조회 표가 중복되었습니다.')
            table=candidate
    if table is None:raise ValueError('공식 조회 표의 열 구조가 변경되었습니다.')
    records=[];skipped=0
    for tr in table.select('tbody tr'):
        cells=tr.find_all('td',recursive=False)
        if not cells:continue
        if len(cells)==1 and total==0 and cells[0].get('colspan'):continue
        if len(cells)!=len(headers):skipped+=1;continue
        for node in tr.select('.s-th,.th-title'):node.decompose()
        raw=dict(zip(headers,(clean(c) for c in cells)))
        try:number=int(raw.pop('순번').replace(',',''))
        except ValueError:skipped+=1;continue
        approved=norm_date(raw.get(date_field))
        cancel=norm_date(raw.get('취소/취하일자'))
        # 일부 행의 날짜·제목 누락으로 전체 수집을 중단하지 않는다.
        if not approved or not raw.get(title_field):skipped+=1;continue
        within=start<=approved<=end
        if not within and not (kind=='drug' and cancel and start<=cancel<=end):
            skipped+=1;continue
        href=''
        for anchor in cells[headers.index(title_field)].select('a[href]'):
            link=urljoin(ROOT,anchor['href'])
            if urlsplit(link).scheme=='https' and urlsplit(link).hostname==DOMAIN:
                href=link;break
        query=parse_qs(urlsplit(href).query)
        if kind=='clinical':
            stable=':'.join(query.get(k,[''])[0] for k in ('clinicExamSeq','clinicExamNo','receiptNo'))
            if not stable.strip(':'):skipped+=1;continue
        elif kind=='drug':
            stable=query.get('itemSeq',[''])[0]
            if not stable:skipped+=1;continue
        else:
            # No public event number: retain identical-row multiplicity and expose derived identity.
            stable=hashlib.sha256(json.dumps(raw,sort_keys=True,ensure_ascii=False).encode()).hexdigest()
        records.append(dict(number=number,raw=raw,approved=approved,within=within,stable=stable,
                            href=href,title=raw[title_field],section=section))
    if total==0 and records:raise ValueError('공식 조회 건수와 실제 행이 맞지 않습니다. 잠시 후 다시 시도해 주세요.')
    return total,records,skipped

def fetch_approval(kind,start,end,session=None):
    if kind not in SPECS:raise ValueError('Unknown approval category')
    own=session is None
    session=session or requests.Session()
    all_rows=[];expected=None;skipped_total=0;seen=0;seen_numbers=set()
    try:
        for page in range(1,MAX_PAGES+1):
            url=approval_url(kind,start,end,page)
            response=get(session,url,DOMAIN)
            total,rows,skipped=parse_approval_page(response.content,kind,start,end);skipped_total+=skipped
            if expected is None:expected=total
            if total!=expected:raise ValueError('페이지 사이 공식 조회 건수가 바뀌었습니다.')
            # 같은 페이지가 반복되면 건수 초과보다 순번 중복이 실제 원인이다.
            numbers=[row['number'] for row in rows]
            if len(set(numbers))!=len(numbers) or seen_numbers.intersection(numbers):
                raise ValueError('공식 조회 페이지가 반복되어 순번이 중복됐습니다. 잠시 후 다시 시도해 주세요.')
            seen_numbers.update(numbers)
            seen+=len(rows)+skipped
            all_rows.extend(rows)
            if seen>total:raise ValueError('공식 조회 건수보다 많은 행이 반환됐습니다. 잠시 후 다시 시도해 주세요.')
            if seen==total:break
        else:raise ValueError('페이지 제한에 도달하여 전체 수집을 완료하지 못했습니다.')
    finally:
        if own:session.close()
    return {'total':expected,'pages':page,'rows':all_rows,'skipped':skipped_total,'query_url':approval_url(kind,start,end)}

def ensure_single_approval_mode(con,kind,edition,mode):
    other='official_csv_'+kind if mode=='live' else 'official_live_'+kind
    if con.execute('SELECT 1 FROM items WHERE source_key=? AND published_at BETWEEN ? AND ? LIMIT 1',
                   (other,edition['period_start'],edition['period_end'])).fetchone():
        raise ValueError('같은 기간·자료 유형에 다른 방식으로 등록된 자료가 있습니다. 중복 방지를 위해 자동 혼합하지 않습니다.')

def save_live_approval(con,kind,edition,result):
    ensure_single_approval_mode(con,kind,edition,'live')
    stats={'new':0,'changed':0,'unchanged':0};occurrence=Counter()
    accepted=0;cancelled=0
    for row in result['rows']:
        if not row['within']:
            cancelled+=1;continue
        identity=row['stable']+':'+row['approved']
        occurrence[identity]+=1
        if kind!='treatment' and occurrence[identity]>1:raise ValueError('공식 원본 식별자가 중복되었습니다.')
        event=identity+(':'+str(occurrence[identity]) if kind=='treatment' else '')
        path=SPECS[kind][0]
        save_item(con,dict(source_key='official_live_'+kind,source_group=kind,section=row['section'],
             source_id=event,url=ROOT+path,title=row['title'],published_at=row['approved'],
             verification='official_public_list',relevance='relevant',mandatory=True,
             original_metadata={'approval_row':row['raw'],'approval_kind':kind,
                                'source_url':row['href'] or result['query_url'],
                                'identity_method':'public_fields_and_occurrence' if kind=='treatment' else 'public_event_id'}),stats=stats)
        accepted+=1
    return {'records':accepted,'official_total':result['total'],'cancelled_only':cancelled,
            'pages':result['pages'],'skipped':result.get('skipped',0),'save_counts':stats,'query_url':result['query_url']}


def import_approval_csv(con,path,kind='clinical'):
    from pathlib import Path
    return import_approval_bytes(con,Path(path).read_bytes(),kind)


def import_approval_bytes(con,content,kind='clinical',edition=None):
    """User-provided export fallback. CSV metadata is NOT an official source verification.
    Supports clinical/treatment/drug. No original event ID is invented.
    """
    import csv,hashlib
    from pathlib import Path
    if kind not in ('clinical','treatment','drug'):raise ValueError('Unknown approval category')
    decoded=None
    for codec in ('utf-8-sig','cp949'):
        try:decoded=content.decode(codec);break
        except UnicodeDecodeError:pass
    if decoded is None:raise ValueError('CSV encoding not supported')
    import io
    rows=csv.DictReader(io.StringIO(decoded))
    if not rows.fieldnames:raise ValueError('Empty CSV')
    official={'clinical':'https://nedrug.mfds.go.kr/searchClinic',
              'treatment':'https://nedrug.mfds.go.kr/pbp/CCBBQ01',
              'drug':'https://nedrug.mfds.go.kr/pbp/CCBAE01'}
    n=0;skipped=[]
    for line,src in enumerate(rows,2):
        src={str(k or '').strip():str(v or '').strip() for k,v in src.items()}
        def field(*names):return next((src[x] for x in names if src.get(x)),'')
        approved=norm_date(field('승인일','승인일자','허가일','허가일자'))
        title=(field('임상시험제목','임상시험 제목','제목') if kind=='clinical' else
               field('제품명','품목명','제품명칭'))
        if not approved or not title:
            skipped.append({'line':line,'reason':'required approval date or title missing'});continue
        if edition and not edition['period_start']<=approved<=edition['period_end']:
            skipped.append({'line':line,'reason':'outside edition period'});continue
        if con.execute("SELECT 1 FROM items WHERE source_key=? AND published_at=? LIMIT 1",
                       ('official_live_'+kind,approved)).fetchone():
            raise ValueError('같은 날짜에 공식 자동 수집 자료가 있습니다. CSV와 자동 자료를 혼합하지 않습니다.')
        event=field('승인번호','접수번호','허가번호') or hashlib.sha256(json.dumps(src,sort_keys=True,ensure_ascii=False).encode()).hexdigest()[:20]
        source_key=f'official_csv_{kind}'
        item={'source_key':source_key,'source_group':kind,
              'section':{'clinical':'clinical.approval','treatment':'clinical.treatment','drug':'drug.approvals'}[kind],
              'source_id':event+':'+approved+':'+field('승인유형','구분','변경구분'),
              'url':official[kind],'title':title,
              'published_at':approved,'verification':'provided_export_not_source_verified',
              'relevance':'relevant','mandatory':True,
              'original_metadata':{'csv_row':src,'csv_line':line,'approval_kind':kind}}
        save_item(con,item);n+=1
    con.commit()
    log_run(con,f'csv_{kind}',None,None,'partial',0,n,
            {'method':'user_provided_csv','skipped':skipped,'not_official_live_collection':True},edition_id=edition['id'] if edition else None)
    return {'imported':n,'skipped':skipped}

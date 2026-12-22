"""자료 수집 - 언론 5곳: 메디칼타임즈 전용 파싱과 시작 주소 정규화."""

from urllib.parse import parse_qs, parse_qsl, urlencode, urljoin, urlsplit, urlunsplit

import requests
from bs4 import BeautifulSoup

from meditip.collect.common import (
    _page_param,
    get,
    list_next_url,
    norm_date,
)
from meditip.core.messages import MessageError
from meditip.core.metadata_quality import strip_rank_prefix


def medicaltimes_article_id(url):
    p=urlsplit(url)
    if p.scheme!='https' or p.hostname!='www.medicaltimes.com' or p.path!='/Main/News/NewsView.html':
        return None
    ids=parse_qs(p.query).get('ID',[])
    return ids[0] if len(ids)==1 and ids[0].isdecimal() else None


def parse_medicaltimes_list(content,base,section):
    """Only dedicated list cards; do not let sidebar or body links overwrite metadata."""
    from meditip.core.metadata_quality import title_needs_review
    soup=BeautifulSoup(content,'html.parser');out={}
    for card in soup.select('article.newsList_cont'):
        a=card.select_one('a[href]')
        if a is None:continue
        sid=medicaltimes_article_id(urljoin(base,a['href']))
        if not sid:continue
        heading=a.select_one('.headLine')
        date_node=a.select_one('.newsList_cont_date')
        title=strip_rank_prefix(' '.join(heading.get_text(' ',strip=True).split())) if heading else ''
        raw_date=date_node.get_text(' ',strip=True) if date_node else ''
        date=norm_date(raw_date)
        row=dict(source_key='medicaltimes',source_group='industry',section=section,
                 source_id=sid,url='https://www.medicaltimes.com/Main/News/NewsView.html?ID='+sid,
                 title=title or '[제목 확인 필요] 메디칼타임즈 기사 '+sid,published_at=date,
                 verification='metadata_only' if title else 'needs_title_review',
                 relevance='review_needed',mandatory=False,
                 original_metadata={'discovery_method':'medicaltimes_list','list_url':base,
                                    'title_extraction':'dedicated_headline' if title else 'missing',
                                    'date_extraction':'dedicated_list_date' if date else 'unknown',
                                    'raw_date_text':raw_date[:150]})
        if title_needs_review(row):row['verification']='needs_title_review'
        quality=lambda x:(x['verification']!='needs_title_review',bool(x['published_at']))
        if sid not in out or quality(row)>quality(out[sid]):out[sid]=row
    return list(out.values())


def medicaltimes_next_url(content,current_url,seen_urls):
    return list_next_url(content,current_url,seen_urls)


def parse_medicaltimes_detail(content,url):
    """Verify only visible headline and explicitly labelled publication date."""
    from meditip.core.metadata_quality import title_needs_review
    if not medicaltimes_article_id(url):raise MessageError('MEDICALTIMES_URL_INVALID')
    soup=BeautifulSoup(content,'html.parser')
    headings=soup.select('.viewTitle_wrap #NewsTitle')
    dates=soup.select('.viewTitle_wrap .date_info span')
    if len(headings)!=1:raise MessageError('ARTICLE_TITLE_MISSING')
    title=strip_rank_prefix(' '.join(headings[0].get_text(' ',strip=True).split()))
    if title_needs_review({'source_key':'medicaltimes','title':title}):raise MessageError('ARTICLE_TITLE_UNVERIFIED')
    published={norm_date(n.get_text(' ',strip=True)) for n in dates if n.get_text(' ',strip=True).startswith('발행날짜:')}
    if len(published)!=1 or None in published:raise MessageError('ARTICLE_DATE_UNVERIFIED')
    return {'title':title,'published_at':published.pop()}


def fetch_medicaltimes_detail(url):
    sid=medicaltimes_article_id(url)
    if not sid:raise MessageError('MEDICALTIMES_URL_INVALID')
    target='https://www.medicaltimes.com/Main/News/NewsView.html?ID='+sid
    with requests.Session() as session:
        try:res=get(session,target,'www.medicaltimes.com')
        except requests.RequestException as exc:raise MessageError('ARTICLE_LOOKUP_FAILED', diagnostic='원문 조회 실패: '+type(exc).__name__) from exc
        if medicaltimes_article_id(res.url)!=sid:raise MessageError('ARTICLE_ID_MISMATCH')
        return parse_medicaltimes_detail(res.content,res.url)


def normalize_start_url(url,key=None):
    """메디칼타임즈 목록은 page=0이 1페이지, page=1이 2페이지다.

    저장된 주소가 page=1이면 첫 페이지를 건너뛰므로 시작 페이지를
    0으로 맞춘다. 약업신문은 num_start 오프셋이 1페이지 0, 2페이지
    16, 3페이지 32라 시작 주소에 num_start가 없으면 0을 붙인다.
    다른 수집원의 주소는 그대로 둔다.
    """
    if key=='yakup':
        base=urlsplit(url)
        query=dict(parse_qsl(base.query,keep_blank_values=True))
        if 'num_start' not in query:
            query['num_start']='0'
            return urlunsplit((base.scheme,base.netloc,base.path,urlencode(query),''))
        return url
    if key!='medicaltimes':
        return url
    base=urlsplit(url)
    query=dict(parse_qsl(base.query,keep_blank_values=True))
    name,_=_page_param(base.query)
    query[name or 'page']='0'
    return urlunsplit((base.scheme,base.netloc,base.path,urlencode(query),''))

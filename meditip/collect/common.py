"""자료 수집 공통: 수집원 정의, 날짜·페이지 이동, 목록 공통 파싱 도구."""
import email.utils
import json
import re
import time
import xml.etree.ElementTree as ET
from datetime import datetime, timezone
from urllib.parse import urljoin, urlparse, parse_qs, parse_qsl, urlencode, urlsplit, urlunsplit
import requests
from bs4 import BeautifulSoup
from meditip.core.db import save_item, log_run
from meditip.core.metadata_quality import strip_rank_prefix

UA='MeditipNewsletterMVP/0.1 (public metadata; manual newsletter review)'
DATE_RE=re.compile(r'(?<!\d)((?:20\d\d)[.\-/](?:0?[1-9]|1[0-2])[.\-/](?:0?[1-9]|[12]\d|3[01]))(?!\d)')
MAX_RECORDS_PER_SOURCE=60
MAX_SCAN_PAGES=50
MAX_RECORDS_LIMIT=500
CONNECT_TIMEOUT_SECONDS=5
READ_TIMEOUT_SECONDS=15
FIRST_PAGE_READ_TIMEOUT_SECONDS=40
MAX_RESPONSE_BYTES=8_000_000
ERROR_TEXT_LIMIT=260
ARTICLE_RE=re.compile(r'(?:/brd/m_\d+/view\.do\?[^#]*seq=\d+|articleView\.html\?idxno=\d+|NewsView\.html\?ID=\d+|mode=view[^#]*nid=\d+|/user/news/\d+)',re.I)


# 수집원별 파싱·페이지 이동·기간 수집 정의. config/sources.yaml의
# label/pagination/parse와 같은 값을 코드에도 명시해, 설정이 비어 있어도
# 수집 방식이 드러나게 한다. 기간 지정 시:
# - server_period_page: 서버에 srchFr/srchTo 기간 조건 + page 전송, 날짜 재확인
# - page_param/load_more_page/offset_num_start: 목록 링크를 따라 페이지를
#   넘기며 날짜로 거르고, 페이지 전체가 기간 시작일보다 오래되면 중단
# - official_total_page: 승인·허가 전용(approval_live), 공식 총건수만큼 수집
SOURCE_PROFILES={
 'guides_staff':('공무원지침서','mfds_board_link_or_onclick','server_period_page'),
 'guides_citizen':('민원인안내서','mfds_board_link_or_onclick','server_period_page'),
 'preannouncements':('입법·행정예고','mfds_board_link_or_onclick','server_period_page'),
 'enacted_notices':('제·개정고시','mfds_board_link_or_onclick','server_period_page'),
 'laws':('법령','mfds_board_link_or_onclick','server_period_page'),
 'press':('보도자료','mfds_board_link_or_onclick','server_period_page'),
 'notice':('공지','mfds_board_link_or_onclick','server_period_page'),
 'announcement':('공고','mfds_board_link_or_onclick','server_period_page'),
 'dailypharm':('데일리팜','generic_article_link','page_param'),
 'medisobizanews':('메디소비자뉴스','generic_article_link','page_param'),
 'medicaltimes':('메디칼타임즈','medicaltimes_card','page_param'),
 'kpanews':('약사공론','generic_article_link','load_more_page'),
 'yakup':('약업신문','generic_article_link','offset_num_start'),
}
PAGINATION_LABELS={
 'server_period_page':'서버 기간 조건 + page',
 'page_param':'page 파라미터',
 'load_more_page':'더보기 data-page',
 'offset_num_start':'num_start 오프셋',
 'official_total_page':'공식 총건수 기준 page',
}
PARSE_LABELS={
 'mfds_board_link_or_onclick':'게시판 목록 링크·onclick 행',
 'generic_article_link':'범용 기사 링크 목록',
 'medicaltimes_card':'메디칼타임즈 전용 카드',
 'approval_table':'공식 조회 표',
}



def source_profile(spec):
    """Label/parse/pagination for one source; custom sources get group defaults."""
    label,parse,pagination=SOURCE_PROFILES.get(spec.get('key'),(spec.get('label') or spec.get('key',''),
        'mfds_board_link_or_onclick' if spec.get('group')=='mfds' else 'generic_article_link',
        'server_period_page' if spec.get('group')=='mfds' else 'page_param'))
    return {'label':spec.get('label') or label,
            'parse':spec.get('parse') or parse,
            'pagination':spec.get('pagination') or pagination}


def norm_date(text):
    if not text:return None
    km=re.search(r'(20\d\d)년\s*(\d{1,2})월\s*(\d{1,2})일',text)
    if km:
        try:return datetime(int(km.group(1)),int(km.group(2)),int(km.group(3))).date().isoformat()
        except ValueError:return None
    m=DATE_RE.search(text)
    if m:
        try: return datetime.strptime(re.sub(r'[./]','-',m.group(1)),'%Y-%m-%d').date().isoformat()
        except ValueError:return None
    try:
        dt=email.utils.parsedate_to_datetime(text)
        return dt.date().isoformat()
    except (ValueError,TypeError,IndexError):return None


def read_timeout_for(key,page):
    # 메디칼타임즈는 오랜만에 접속하면 첫 응답이 매우 느려 첫 페이지만
    # 읽기 제한을 40초로 늘린다. 이후 페이지와 다른 수집원은 15초 유지.
    return FIRST_PAGE_READ_TIMEOUT_SECONDS if key=='medicaltimes' and page==1 else READ_TIMEOUT_SECONDS


def get(session,url,allowed_domain,read_timeout=READ_TIMEOUT_SECONDS):
    p=urlparse(url)
    if p.scheme!='https' or p.hostname!=allowed_domain:raise ValueError('Unapproved source domain')
    res=session.get(url,timeout=(CONNECT_TIMEOUT_SECONDS,read_timeout),headers={'User-Agent':UA,'Accept-Encoding':'gzip, deflate'},allow_redirects=True)
    res.raise_for_status()
    if urlparse(res.url).hostname!=allowed_domain: raise ValueError('Redirect crossed source domain')
    if len(res.content)>MAX_RESPONSE_BYTES:raise ValueError('Response too large')
    return res


def parse_feed(content,base,source_key,section):
    root=ET.fromstring(content)
    out=[]
    # RSS2 and Atom supported; XML is not an authenticated completeness signal
    is_atom=root.tag.endswith('feed')
    nodes=root.findall('{http://www.w3.org/2005/Atom}entry') if is_atom else root.findall('.//item')
    for el in nodes:
        def child(name):
            for x in el:
                if x.tag.rsplit('}',1)[-1]==name:return (x.text or '').strip()
            return ''
        title=strip_rank_prefix(re.sub(r'\s+',' ',BeautifulSoup(child('title'),'html.parser').get_text(' ',strip=True)))
        url=''
        if is_atom:
            for link in el:
                if link.tag.rsplit('}',1)[-1]=='link' and link.get('href') and link.get('rel','alternate')=='alternate':url=link.get('href');break
        else:url=child('link')
        url=urljoin(base,url)
        if not title or urlparse(url).scheme not in ('https','http'):continue
        if urlparse(url).hostname!=urlparse(base).hostname:continue
        out.append({'source_key':source_key,'source_group':'mfds','section':section,
                    'url':url,'source_id':child('guid') or None,'title':title,
                    'published_at':norm_date(child('pubDate') or child('published') or child('updated')),
                    'verification':'metadata_only', 'mandatory':False,
                    'relevance':'review_needed','original_metadata':{'discovery_method':'rss','rss_url':base}})
    return out


def _linked_title(anchor):
    """Prefer a dedicated headline; never silently treat an article excerpt as a verified title."""
    raw=' '.join(anchor.get_text(' ',strip=True).split())
    candidates=[]
    for attr in ('title','aria-label'):
        if anchor.get(attr):candidates.append(str(anchor.get(attr)).strip())
    # Site-specific lists often put the title in a nested h2/h3 or subject/tit element.
    for el in anchor.select('h1,h2,h3,h4,h5,[class*="title"],[class*="subject"],[class*="tit"]'):
        candidates.append(' '.join(el.get_text(' ',strip=True).split()))
    candidates.append(raw)
    for title in candidates:
        title=strip_rank_prefix(title)
        if 8 <= len(title) <= 190 and '\n' not in title:
            return title, 'metadata_only', raw
    if len(raw) >= 8:
        # Display a clearly *unverified* excerpt while preserving the complete link text as evidence.
        return '[제목 확인 필요] '+strip_rank_prefix(raw)[:85]+('…' if len(raw)>85 else ''), 'needs_title_review', raw
    return None, 'needs_title_review', raw


def _short_date_with_period_year(text,period):
    """연도 없는 MM-DD HH:MM 날짜(약사공론)에 기간 기준 연도를 붙인다.

    기간에 가장 가까운 연도를 골라 연말연시 기간에서는 12월 기사가
    전년도, 1월 기사가 다음 해로 붙는다.
    """
    if not period:return None
    m=re.search(r'(?<!\d)(0?[1-9]|1[0-2])-(0?[1-9]|[12]\d|3[01])\s+\d{1,2}:\d{2}',text)
    if not m:return None
    start=datetime.strptime(period[0],'%Y-%m-%d').date()
    end=datetime.strptime(period[1],'%Y-%m-%d').date()
    best=None
    for year in range(start.year-1,end.year+2):
        try:candidate=datetime(year,int(m.group(1)),int(m.group(2))).date()
        except ValueError:continue
        distance=0 if start<=candidate<=end else min(abs((candidate-start).days),abs((candidate-end).days))
        if best is None or distance<best[0]:best=(distance,candidate)
    return best[1].isoformat() if best else None


def _listed_date(context,mfds=False,source_key=None,period=None):
    """Prefer structured date elements before surrounding-list text.

    MFDS board rows end with the posting-date column, after the title,
    department, view count and attachment names.  A full date inside the
    title (e.g. a notice citing 2026-12-15) or a long row pushing the
    date column past a fixed text window must not win over that column,
    so MFDS rows take the last full date in the whole row.
    """
    for el in context.select('time[datetime],[datetime],[class*="date"],[class*="time"]')[:12]:
        value=el.get('datetime') or el.get('data-date') or el.get_text(' ',strip=True)
        found=norm_date(str(value))
        if found:return found,'structured_list_date'
    text=context.get_text(' ',strip=True)
    if mfds:
        dates=[norm_date(m.group(1)) for m in DATE_RE.finditer(text)]
        dates=[d for d in dates if d]
        if dates:return dates[-1],'mfds_row_date_column'
        return None,'unknown'
    if source_key=='dailypharm':
        # 데일리팜 목록 항목은 제목+긴 요약 뒤 말미에 발행 일시가 붙는다.
        # 요약 속 날짜가 아니라 말미 일시를 발행일로 읽는다.
        stamps=re.findall(r'(20\d\d-\d{2}-\d{2})\s+\d{1,2}:\d{2}:\d{2}',text)
        if stamps:return stamps[-1],'dailypharm_trailing_datetime'
    result=norm_date(text[:500])
    if result:return result,'list_context'
    short=_short_date_with_period_year(text,period)
    if short:return short,'short_date_period_year'
    return None,'unknown'


PAGE_PARAM_NAMES=('page','pageno','page_no','pg','p','pagenum','page_num','currentpage','current_page','pageindex','page_index','curpage','pagenumber')


def _page_param(query):
    for k,v in parse_qsl(query,keep_blank_values=True):
        if k.lower() in PAGE_PARAM_NAMES and v.isdecimal():
            return k,int(v)
    return None,None


def _list_current_page(soup,current_url):
    _,page_no=_page_param(urlsplit(current_url).query)
    if page_no is not None:return page_no
    for el in soup.select('a.on,a.active,a.current,span.on,span.active,span.current,strong.on'):
        label=' '.join(el.get_text(' ',strip=True).split())
        if label.isdecimal():return int(label)
    return 1


def _list_form_url(soup,current_url,target):
    """Build a page URL from the list page's own form fields (JS pagination)."""
    fields={}
    page_fields=set()
    for form in soup.find_all('form'):
        for field in form.find_all('input'):
            name=field.get('name')
            if not name:continue
            if name.lower() in PAGE_PARAM_NAMES:page_fields.add(name)
            elif (field.get('type') or 'text').lower() in ('hidden','text'):
                fields.setdefault(name,field.get('value') or '')
    if len(page_fields)!=1:return None
    query=dict(parse_qsl(urlsplit(current_url).query,keep_blank_values=True))
    for name,value in fields.items():query.setdefault(name,value)
    query[page_fields.pop()]=str(target)
    base=urlsplit(current_url)
    return urlunsplit((base.scheme,base.netloc,base.path,urlencode(query),''))


def _page_query_url(current_url,target):
    """Next page from the current URL itself, keeping its other parameters.

    Medicaltimes list URLs carry page plus MainCate/SubCate/News_Level/
    SectionTop/ReporterID/TargetDate/keyword; when JS pagination cannot be
    rebuilt from form fields, only the page value changes.
    """
    base=urlsplit(current_url)
    query=dict(parse_qsl(base.query,keep_blank_values=True))
    name,_=_page_param(base.query)
    query[name or 'page']=str(target)
    return urlunsplit((base.scheme,base.netloc,base.path,urlencode(query),''))


def _pagination_extra_params(soup):
    """total/box_idxno from the page's own pagination links (NDSoft lists).

    articleList platforms carry total/box_idxno alongside page; dropping
    them can make the server repeat the first page, which the scan then
    reads as a repeated signature and stops after one page.
    """
    extra={}
    for a in soup.find_all('a',href=True):
        for name,value in parse_qsl(urlsplit(a['href']).query,keep_blank_values=True):
            if name in ('total','box_idxno') and name not in extra:
                extra[name]=value
    return extra


def list_next_url(content,current_url,seen_urls,page_fallback=False):
    """Follow the list page's own pagination; never guess parameter names.

    Numeric labels decide the target page, so an unrecognised parameter name
    cannot reorder pages lexicographically (10 before 2) or send the scan
    back to page 1. JavaScript pagination anchors are rebuilt from the
    page's own form fields.
    """
    soup=BeautifulSoup(content,'html.parser')
    current=_list_current_page(soup,current_url)
    candidates=[]
    for a in soup.find_all('a',href=True):
        label=' '.join(a.get_text(' ',strip=True).split())
        if label.isdecimal():target=int(label)
        elif label in ('다음','다음페이지','>','›','»','Next','next'):target=None
        else:continue
        href=urljoin(current_url,a['href'])
        if ARTICLE_RE.search(href):continue  # 순위 숫자 기사 링크는 페이지가 아니다
        u=urlsplit(href)
        here=urlsplit(current_url)
        if u.scheme=='https' and u.hostname==here.hostname and u.path==here.path:
            # href의 page 값이 실제 페이지 번호다. 메디칼타임즈는 0부터
            # 시작해 표시 라벨 1이 page=0, 라벨 2가 page=1이다.
            _,href_page=_page_param(u.query)
            if href_page is not None:target=href_page
            if target is not None and target<=current:continue
            merged=dict(parse_qsl(here.query,keep_blank_values=True))
            merged.update(dict(parse_qsl(u.query,keep_blank_values=True)))
            url=urlunsplit((u.scheme,u.netloc,u.path,urlencode(merged),''))
        else:
            if target is None:
                numbers=re.findall(r'\d+',(a.get('onclick') or '')+' '+a['href'])
                target=int(numbers[-1]) if numbers else None
            if target is None or target<=current:continue
            url=_list_form_url(soup,current_url,target) or _page_query_url(current_url,target)
        if url in seen_urls or url==current_url:continue
        candidates.append((target if target is not None else 10**9,url))
    if candidates:
        candidates.sort()
        return candidates[0][1]
    # "더보기" (load-more) lists such as kpanews have no numeric pagination.
    # The button's data-page attribute is the next page number (confirmed
    # from the kpanews button markup: class "list-btn-more", data-page="5"),
    # and the server serves that page directly with ?page=N (the same
    # articleList platform medisobizanews paginates with ?page=N). Without
    # a usable data-page, fall back to incrementing the current page.
    for el in soup.find_all(['a','button']):
        label=' '.join(el.get_text(' ',strip=True).split())
        if label not in ('더보기','더 보기'):continue
        data_page=(el.get('data-page') or '').strip()
        target=int(data_page) if data_page.isdecimal() else None
        if target is not None and target<=current:target=None
        if target is None:
            href=el.get('href') or ''
            if href and not href.startswith(('javascript:','#')):
                url=urljoin(current_url,href)
                if url not in seen_urls and url!=current_url:return url
            target=current+1
        url=_list_form_url(soup,current_url,target)
        if url is None:
            name,current_no=_page_param(urlsplit(current_url).query)
            query=dict(parse_qsl(urlsplit(current_url).query,keep_blank_values=True))
            for pname,pvalue in _pagination_extra_params(soup).items():
                query.setdefault(pname,pvalue)
            query[name or 'page']=str(target)
            base=urlsplit(current_url)
            url=urlunsplit((base.scheme,base.netloc,base.path,urlencode(query),''))
        return url if url not in seen_urls and url!=current_url else None
    query=dict(parse_qsl(urlsplit(current_url).query,keep_blank_values=True))
    if query.get('num_start','').isdecimal():
        # 약업신문 오프셋 페이징: 숫자 링크가 없어도 16씩 올려 요청한다.
        query['num_start']=str(int(query['num_start'])+16)
        base=urlsplit(current_url)
        url=urlunsplit((base.scheme,base.netloc,base.path,urlencode(query),''))
        if url not in seen_urls and url!=current_url:
            return url
    if page_fallback:
        # page 파라미터 수집원인데 숫자·다음·더보기 링크를 찾지 못한 경우:
        # 현재 주소의 파라미터를 유지한 채 page만 올려 직접 요청한다.
        # 서버가 page를 무시하면 같은 목록 반복 검사에서 멈춘다.
        query=dict(parse_qsl(urlsplit(current_url).query,keep_blank_values=True))
        for pname,pvalue in _pagination_extra_params(soup).items():
            query.setdefault(pname,pvalue)
        name,_=_page_param(urlsplit(current_url).query)
        query[name or 'page']=str(current+1)
        base=urlsplit(current_url)
        url=urlunsplit((base.scheme,base.netloc,base.path,urlencode(query),''))
        if url not in seen_urls and url!=current_url:
            return url
    return None


# 알려진 수집원의 목록 시작 주소. 예전 설정에 홈페이지 주소가 남아 있으면
# 목록 주소로 바꿔, 첫 화면 기사만 읽고 끝나는 수집을 막는다.
DEFAULT_LIST_URLS={
 'medisobizanews':'https://www.medisobizanews.com/news/articleList.html?box_idxno=&view_type=sm',
 'kpanews':'https://www.kpanews.co.kr/news/articleList.html?view_type=sm',
}


def _known_list_url(spec):
    default=DEFAULT_LIST_URLS.get(spec.get('key'))
    if default and urlsplit(spec.get('url') or '').path in ('','/'):
        return default
    return spec.get('url')


def source_specs(config):
    for board in config['sources']['mfds']['boards']:
        spec={**board,'group':'mfds','method':'mfds_board'}
        yield {**spec,**source_profile(spec)}
    for media in config['sources']['industry']['media']:
        spec={**media,'group':'industry','method':'public_list','html_section':'industry.unclassified'}
        spec['url']=_known_list_url(spec)
        yield {**spec,**source_profile(spec)}

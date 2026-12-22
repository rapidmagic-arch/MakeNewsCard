"""Small metadata-first collectors. Browser/API/Excel remain independent adapters.
No login bypass, no hidden endpoints and no completeness claims without audit.
"""
import email.utils
import json
import re
import time
import xml.etree.ElementTree as ET
from datetime import date, datetime, timezone
from urllib.parse import urljoin, urlparse, parse_qs, parse_qsl, urlencode, urlsplit, urlunsplit
import requests
from bs4 import BeautifulSoup
from .db import save_item, log_run
from .metadata_quality import strip_rank_prefix

UA='MeditipNewsletterMVP/0.1 (public metadata; manual newsletter review)'
DATE_RE=re.compile(r'(?<!\d)((?:20\d\d)[.\-/](?:0?[1-9]|1[0-2])[.\-/](?:0?[1-9]|[12]\d|3[01]))(?!\d)')
MAX_RECORDS_PER_SOURCE=60
MAX_SCAN_PAGES=50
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


def get(session,url,allowed_domain):
    p=urlparse(url)
    if p.scheme!='https' or p.hostname!=allowed_domain:raise ValueError('Unapproved source domain')
    res=session.get(url,timeout=(5,15),headers={'User-Agent':UA,'Accept-Encoding':'gzip, deflate'},allow_redirects=True)
    res.raise_for_status()
    if urlparse(res.url).hostname!=allowed_domain: raise ValueError('Redirect crossed source domain')
    if len(res.content)>8_000_000:raise ValueError('Response too large')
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


DATETIME_RE=re.compile(r'(?<!\d)(20\d\d)[.\-/](0?[1-9]|1[0-2])[.\-/](0?[1-9]|[12]\d|3[01])\s+\d{1,2}:\d{2}(?::\d{2})?')
# 약사공론 목록 날짜는 연도 없이 "12-22 19:29" 형태로 표시된다.
SHORT_DATETIME_RE=re.compile(r'(?<!\d)(0?[1-9]|1[0-2])[-/.](0?[1-9]|[12]\d|3[01])\s+\d{1,2}:\d{2}(?::\d{2})?(?!\d)')

def _short_date(month,day,period):
    """Attach a year to a year-less MM-DD list date using the period.

    The candidate year (period years +-1) whose date lies closest to the
    collection period wins, so a December-January period maps December
    items to the earlier year and January items to the later year, and
    items just outside the period stay outside instead of being undated.
    """
    if not period:return None
    try:
        start=date.fromisoformat(period[0]);end=date.fromisoformat(period[1])
    except (ValueError,TypeError,IndexError):return None
    best=None
    for year in range(start.year-1,end.year+2):
        try:candidate=date(year,int(month),int(day))
        except ValueError:continue
        distance=0 if start<=candidate<=end else min(abs((candidate-start).days),abs((candidate-end).days))
        if best is None or distance<best[0]:best=(distance,candidate)
    return best[1].isoformat() if best else None

def _listed_date(context,period=None):
    """Prefer structured date elements before surrounding-list text.

    Dailypharm list items carry the full excerpt and put the publication
    datetime (YYYY-MM-DD HH:MM:SS) at the very end, past the first 500
    characters; excerpt dates mentioned in the body must not win. A
    trailing datetime in the item text is therefore checked before the
    plain date scan.
    """
    for el in context.select('time[datetime],[datetime],[class*="date"],[class*="time"]')[:12]:
        value=el.get('datetime') or el.get('data-date') or el.get_text(' ',strip=True)
        found=norm_date(str(value))
        if found:return found,'structured_list_date'
        short=SHORT_DATETIME_RE.search(str(value))
        if short:
            found=_short_date(short.group(1),short.group(2),period)
            if found:return found,'structured_short_list_date'
    text=context.get_text(' ',strip=True)
    stamps=DATETIME_RE.findall(text)
    if stamps:
        year,month,day=stamps[-1]
        try:return datetime(int(year),int(month),int(day)).date().isoformat(),'list_datetime'
        except ValueError:pass
    short_stamps=SHORT_DATETIME_RE.findall(text)
    if short_stamps:
        found=_short_date(short_stamps[-1][0],short_stamps[-1][1],period)
        if found:return found,'short_list_datetime'
    result=norm_date(text[:500])
    return result,'list_context' if result else 'unknown'


def medicaltimes_article_id(url):
    p=urlsplit(url)
    if p.scheme!='https' or p.hostname!='www.medicaltimes.com' or p.path!='/Main/News/NewsView.html':
        return None
    ids=parse_qs(p.query).get('ID',[])
    return ids[0] if len(ids)==1 and ids[0].isdecimal() else None


def parse_medicaltimes_list(content,base,section):
    """Only dedicated list cards; do not let sidebar or body links overwrite metadata."""
    from .metadata_quality import title_needs_review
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



PAGE_PARAM_NAMES=('page','pageno','page_no','pg','p','pagenum','page_num','currentpage','current_page','pageindex','page_index','curpage','pagenumber')

def _page_param(query):
    for k,v in parse_qsl(query,keep_blank_values=True):
        if k.lower() in PAGE_PARAM_NAMES and v.isdecimal():
            return k,int(v)
    return None,None


YAKUP_PAGE_SIZE=16  # 약업신문 num_start: 1페이지 0, 2페이지 16, 3페이지 32

def _num_start(query):
    for k,v in parse_qsl(query,keep_blank_values=True):
        if k=='num_start' and v.isdecimal():return int(v)
    return None

def _list_current_page(soup,current_url):
    _,page_no=_page_param(urlsplit(current_url).query)
    if page_no is not None:return page_no
    offset=_num_start(urlsplit(current_url).query)
    if offset is not None:return offset//YAKUP_PAGE_SIZE+1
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
        href=urljoin(current_url,a['href']);u=urlsplit(href)
        if ARTICLE_RE.search(href):continue  # 순위 숫자 등 기사 링크는 페이지 이동이 아니다
        here=urlsplit(current_url)
        if u.scheme=='https' and u.hostname==here.hostname and u.path==here.path:
            # href의 page 값이 실제 페이지 번호다. 메디칼타임즈는 0부터
            # 시작해 표시 라벨 1이 page=0, 라벨 2가 page=1이다.
            _,href_page=_page_param(u.query)
            if href_page is not None:target=href_page
            href_offset=_num_start(u.query)
            if href_offset is not None:target=href_offset//YAKUP_PAGE_SIZE+1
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
    offset=_num_start(urlsplit(current_url).query)
    if offset is not None:
        # 약업신문: 숫자 링크를 못 찾아도 num_start를 16씩 올려 직접 요청한다.
        query=dict(parse_qsl(urlsplit(current_url).query,keep_blank_values=True))
        query['num_start']=str(offset+YAKUP_PAGE_SIZE)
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


def medicaltimes_next_url(content,current_url,seen_urls):
    return list_next_url(content,current_url,seen_urls)


def parse_medicaltimes_detail(content,url):
    """Verify only visible headline and explicitly labelled publication date."""
    from .metadata_quality import title_needs_review
    if not medicaltimes_article_id(url):raise ValueError('메디칼타임즈 기사 URL 확인 필요')
    soup=BeautifulSoup(content,'html.parser')
    headings=soup.select('.viewTitle_wrap #NewsTitle')
    dates=soup.select('.viewTitle_wrap .date_info span')
    if len(headings)!=1:raise ValueError('원문 제목을 확인할 수 없습니다.')
    title=strip_rank_prefix(' '.join(headings[0].get_text(' ',strip=True).split()))
    if title_needs_review({'source_key':'medicaltimes','title':title}):raise ValueError('원문 제목 검증 실패')
    published={norm_date(n.get_text(' ',strip=True)) for n in dates if n.get_text(' ',strip=True).startswith('발행날짜:')}
    if len(published)!=1 or None in published:raise ValueError('원문 발행일을 확인할 수 없습니다.')
    return {'title':title,'published_at':published.pop()}


def fetch_medicaltimes_detail(url):
    sid=medicaltimes_article_id(url)
    if not sid:raise ValueError('메디칼타임즈 기사 URL 확인 필요')
    target='https://www.medicaltimes.com/Main/News/NewsView.html?ID='+sid
    with requests.Session() as session:
        try:res=get(session,target,'www.medicaltimes.com')
        except requests.RequestException as exc:raise ValueError('원문 조회 실패: '+type(exc).__name__) from exc
        if medicaltimes_article_id(res.url)!=sid:raise ValueError('원문 기사 식별자 불일치')
        return parse_medicaltimes_detail(res.content,res.url)


MFDS_SEQ_RES=(
    re.compile(r"view\.do\?[^'\"<>]*?seq=(\d+)",re.I),
    re.compile(r"[?&]seq=(\d+)"),
    re.compile(r"\bseq\s*[:=]\s*['\"]?(\d+)"),
    re.compile(r"(?:fn_?view|go_?view|view_?detail|detail_?view|fn_?detail)\w*\s*\(\s*['\"]?(\d{2,})",re.I),
)

def _mfds_click_seq(el):
    """Seq id from a JS-navigation list item (onclick/href/data attributes)."""
    values=[]
    for attr in ('href','onclick','data-seq','data-id','data-value'):
        if el.get(attr):values.append(str(el.get(attr)))
    field=el.select_one('input[name="seq"][value]') if hasattr(el,'select_one') else None
    if field is not None and str(field.get('value','')).isdecimal():
        return str(field.get('value'))
    for value in values:
        if value.strip().isdecimal() and el.get('data-seq'):
            return value.strip()
        for pattern in MFDS_SEQ_RES:
            m=pattern.search(value)
            if m:return m.group(1)
    return None


def _mfds_click_rows(soup,base,source_key,section,existing):
    """MFDS boards whose list items navigate via onclick instead of href.

    The laws board (m_203) renders number/title/department/date rows whose
    title click is JavaScript; the detail URL form is the same as other
    boards: /brd/m_<board>/view.do?seq=<id>.
    """
    board=re.fullmatch(r'/brd/(m_\d+)/list\.do',urlparse(base).path)
    if not board:return []
    out=[]
    for el in soup.select('a[onclick],li[onclick],tr[onclick],[data-seq]'):
        seq=_mfds_click_seq(el)
        if not seq:continue
        href=f"{urlparse(base).scheme}://{urlparse(base).netloc}/brd/{board.group(1)}/view.do?seq={seq}"
        if href in existing or any(r['url']==href for r in out):continue
        title_el=el if el.name=='a' else (el.select_one('a,[class*="tit"],[class*="subject"],strong,h3,h4') or el)
        title,verification,raw=_linked_title(title_el)
        if not title:continue
        surrounding=el.find_parent('tr') or el.find_parent('li') or el
        date,date_method=_listed_date(surrounding)
        out.append({'source_key':source_key,'source_group':'mfds','section':section,
                    'source_id':seq,'url':href,'title':title,'published_at':date,
                    'verification':verification,'relevance':'review_needed',
                    'mandatory':False,'original_metadata':{'discovery_method':'mfds_board_onclick',
                     'list_url':base,'raw_link_text':raw[:6000],'date_extraction':date_method}})
    return out


def parse_public_list(content,base,source_key,source_group,section,period=None):
    if source_key=='medicaltimes':
        return parse_medicaltimes_list(content,base,section)
    soup=BeautifulSoup(content,'html.parser');out={}
    for a in soup.find_all('a',href=True):
        href=urljoin(base,a['href']);p=urlparse(href)
        if p.hostname!=urlparse(base).hostname or not ARTICLE_RE.search(href):continue
        title, verification, raw_link_text = _linked_title(a)
        if not title:continue
        surrounding=a.find_parent('tr') or a.find_parent('li') or a.find_parent('article') or a.parent
        date,date_method=_listed_date(surrounding,period)
        query=parse_qs(p.query)
        sid=(query.get('seq') or query.get('idxno') or query.get('ID') or query.get('nid') or [None])[0]
        previous=out.get(href)
        if previous and previous['verification']=='metadata_only' and verification=='needs_title_review':
            continue  # a later, noisy duplicate link must not replace a cleaner headline
        out[href]={ 'source_key':source_key,'source_group':source_group,'section':section,
                   'source_id':sid,'url':href,'title':title,'published_at':date,
                   'verification':verification,'relevance':'review_needed',
                   'mandatory':False,'original_metadata':{'discovery_method':'public_list','list_url':base,
                    'title_extraction':'needs_review' if verification=='needs_title_review' else 'headline_candidate',
                    'raw_link_text':raw_link_text[:6000], 'date_extraction':date_method}}
    if source_group=='mfds':
        for row in _mfds_click_rows(soup,base,source_key,section,set(out)):
            out[row['url']]=row
    return list(out.values())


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
    # Approval APIs / Excel and BD files are explicitly separate connectors, not page scraping


def mfds_post_key(url):
    """Stable ID for one MFDS board posting, regardless of page/search parameters."""
    p = urlsplit(url)
    m = re.fullmatch(r'/brd/m_(\d+)/view\.do', p.path)
    seq = parse_qs(p.query).get('seq', [None])[0]
    if p.hostname not in ('www.mfds.go.kr', 'mfds.go.kr') or not m or not seq or not seq.isdecimal():
        return None
    return (m.group(1), seq)


def mfds_canonical_link(url):
    """Strip page/search parameters only when a board/seq identity is verified."""
    key = mfds_post_key(url)
    if key is None:
        return url
    p = urlsplit(url)
    return urlunsplit((p.scheme, p.netloc, p.path, urlencode({'seq': key[1]}), ''))


def mfds_list_url(base, page, start, end):
    """Send the official site's documented search parameter names, verify results client-side too."""
    p = urlsplit(base)
    q = dict(parse_qsl(p.query, keep_blank_values=True))
    # Match the board search form's own parameter set (the laws board m_203
    # list is served with itm_seq/company fields present); page/date override.
    for name, value in (('srchWord',''),('srchTp',''),('itm_seq_1','0'),
                        ('itm_seq_2','0'),('multi_itm_seq','0'),
                        ('company_cd',''),('company_nm','')):
        q.setdefault(name, value)
    q.update(page=str(page), srchFr=start, srchTo=end)
    return urlunsplit((p.scheme, p.netloc, p.path, urlencode(q), ''))


def mfds_rss_ids(spec):
    """RSS board ids for a source: single rss_id and/or rss_ids list, de-duplicated."""
    ids=[]
    for value in [spec.get('rss_id')]+list(spec.get('rss_ids') or []):
        if value and value not in ids:ids.append(value)
    return ids


def mfds_rss_records(session,spec,domain):
    """Fetch every configured official RSS feed for an MFDS source.

    Fallback/cross-check only: board list collection (href or onclick rows)
    is primary; RSS is used when a board page cannot be read at all.
    Returns (records, feeds_read); records carry canonical board links.
    """
    records=[];feeds=0
    for rss_id in mfds_rss_ids(spec):
        url=f'https://www.mfds.go.kr/www/rss/brd.do?brdId={rss_id}'
        r=get(session,url,domain);feeds+=1
        for item in parse_feed(r.content,url,spec['key'],spec['html_section']):
            item['url']=mfds_canonical_link(item['url'])
            records.append(item)
    return records,feeds


def normalize_start_url(url,key=None):
    """메디칼타임즈 목록은 page=0이 1페이지, page=1이 2페이지다.

    저장된 주소가 page=1이면 첫 페이지를 건너뛰므로 시작 페이지를
    0으로 맞춘다. 다른 수집원의 주소는 그대로 둔다.
    """
    base=urlsplit(url)
    query=dict(parse_qsl(base.query,keep_blank_values=True))
    if key=='yakup':
        # 약업신문 1페이지는 num_start=0이다. 없으면 0부터 시작한다.
        if 'num_start' not in query:
            query['num_start']='0'
            return urlunsplit((base.scheme,base.netloc,base.path,urlencode(query),''))
        return url
    if key!='medicaltimes':
        return url
    name,_=_page_param(base.query)
    query[name or 'page']='0'
    return urlunsplit((base.scheme,base.netloc,base.path,urlencode(query),''))


def collect_source(con,spec,start,end,mode='board',max_records=MAX_RECORDS_PER_SOURCE,delay=0.3,session=None,edition_id=None):
    """Collect metadata; never label a limited or unverified scan as complete.

    Pages are followed until the period start is reached, keeping at most
    max_records newest in-range records per source. Approval sources use a
    separate official-total path and are not capped here.
    """
    if isinstance(max_records,bool) or not isinstance(max_records,int) or not 1<=max_records<=500:
        raise ValueError('max_records must be 1..500')
    session=session or requests.Session()
    key=spec['key'];grp=spec['group']
    domain=urlparse(spec['url']).hostname
    records=[];pages=0;issues=[];status='partial'
    seen=set();duplicate_rows=0;undated=0;truncated=False
    audit={'mode':mode,'period':{'start':start,'end':end},'max_records':max_records,'profile':source_profile(spec)}
    cap_issue=f'최신 {max_records}건까지만 가져왔습니다. 기간 안 자료가 더 있어 기간 전체를 다 읽지 못했습니다.'
    try:
        if mode=='rss':
            if grp!='mfds' or not mfds_rss_ids(spec):
                raise ValueError('RSS mapping not configured for this source')
            feed_records,feeds=mfds_rss_records(session,spec,domain);pages+=feeds
            for item in feed_records:
                if item['published_at'] is not None and not (start<=item['published_at']<=end):
                    continue
                identity=mfds_post_key(item['url']) or ('url',item['url'])
                if identity in seen:
                    duplicate_rows+=1;continue
                if len(records)>=max_records:
                    truncated=True;break
                seen.add(identity);records.append(item)
                if item['published_at'] is None:undated+=1
            if truncated:issues.append(cap_issue)
            issues.append('RSS discovery only; list-page coverage must be checked independently')
        else:
            next_url=normalize_start_url(_known_list_url(spec),key);seen_urls=set();prev_signature=None
            for page in range(1,MAX_SCAN_PAGES+1):
                url=(mfds_list_url(spec['url'],page,start,end) if grp=='mfds'
                     else next_url)
                if url in seen_urls:break
                seen_urls.add(url)
                r=get(session,url,domain);pages+=1
                rows=parse_public_list(r.content,r.url,key,grp,spec.get('html_section','industry.unclassified'),period=(start,end))
                if not rows:
                    if page==1 and grp=='mfds' and mfds_rss_ids(spec):
                        # 게시판 직접 수집이 실패한 경우에만 공식 RSS로 대체한다.
                        try:
                            feed_records,feeds=mfds_rss_records(session,spec,domain);pages+=feeds
                        except Exception:
                            feed_records=[]
                        for item in feed_records:
                            published=item['published_at']
                            if published is not None and not (start<=published<=end):continue
                            identity=mfds_post_key(item['url']) or ('url',item['url'])
                            if identity in seen:
                                duplicate_rows+=1;continue
                            if len(records)>=max_records:
                                truncated=True;continue
                            seen.add(identity);records.append(item)
                            if published is None:undated+=1
                        if records or feed_records:
                            issues.append('게시판 목록을 읽지 못해 공식 RSS로 수집했습니다.')
                            if truncated:issues.append(cap_issue)
                            break
                    if page==1:
                        issues.append(f'확인 필요: {page}페이지에서 기사 목록을 읽지 못했습니다. 사이트 구조 확인이 필요합니다.')
                    break
                signature=tuple(x['url'] for x in rows)
                if signature==prev_signature:
                    dated=[x['published_at'] for x in rows if x['published_at']]
                    if dated and min(dated)>=start:
                        issues.append('확인 필요: 다음 페이지가 같은 목록으로 반복되어 기간 전체를 읽지 못했습니다. 수집 URL의 페이지 파라미터를 확인해 주세요.')
                    break # site ignored the page parameter; further pages repeat
                prev_signature=signature
                fresh=0;remaining=False
                for item in rows:
                    published=item['published_at']
                    if published is not None and not (start<=published<=end):continue
                    if grp=='mfds':item['url']=mfds_canonical_link(item['url'])
                    identity=mfds_post_key(item['url']) if grp=='mfds' else None
                    identity=identity or ('url',item['url'])
                    if identity in seen:
                        duplicate_rows+=1;continue
                    if len(records)>=max_records:
                        remaining=True;continue
                    seen.add(identity);records.append(item);fresh+=1
                    if published is None:undated+=1
                dated=[x['published_at'] for x in rows if x['published_at']]
                if len(records)>=max_records and (remaining or (dated and min(dated)>=start)):
                    truncated=True;issues.append(cap_issue);break
                if dated and max(dated)<start:
                    break # whole page older than the period: period start reached
                if len(records)>=max_records:
                    break # cap reached and this page already passed the period start
                if page>=MAX_SCAN_PAGES:
                    if dated and min(dated)>=start:
                        issues.append(f'확인 필요: 최대 {MAX_SCAN_PAGES}페이지까지 읽었으나 수집 기간 시작일 이전 기사에 닿지 못했습니다. 기간을 나눠 수집해 주세요.')
                    break
                if grp=='industry':
                    nxt=list_next_url(r.content,r.url,seen_urls,page_fallback=source_profile(spec)['pagination']=='page_param')
                    if nxt is None:
                        if dated and min(dated)>=start:
                            issues.append('확인 필요: 기간 안 기사가 더 있을 수 있으나 다음 페이지 링크를 찾지 못했습니다.')
                        break
                    next_url=nxt
                time.sleep(delay)
            issues.append('Page coverage unverified; cannot mark complete automatically')
            # Compare only overlapping observed RSS/board IDs. RSS may be truncated.
            if grp=='mfds' and mfds_rss_ids(spec):
                try:
                    rss_records,_feeds=mfds_rss_records(session,spec,domain)
                    rss_ids={x for row in rss_records
                             if row['published_at'] is not None and start<=row['published_at']<=end
                             if (x:=mfds_post_key(row['url'])) is not None}
                    board_ids={x for row in records if (x:=mfds_post_key(row['url'])) is not None}
                    missing=sorted(rss_ids-board_ids)
                    audit['rss_crosscheck']={'status':'compared','rss_identified':len(rss_ids),
                                             'board_identified':len(board_ids),
                                             'rss_not_on_board':[f'm_{b}:seq={seq}' for b,seq in missing[:25]],
                                             'rss_not_on_board_count':len(missing)}
                    if missing:issues.append(f'확인 필요: RSS에는 있으나 게시판 수집에서 확인되지 않은 자료가 {len(missing)}건 있습니다. 원문을 확인해 주세요.')
                except Exception as exc:
                    audit['rss_crosscheck']={'status':'failed', 'error':type(exc).__name__}
                    issues.append('RSS comparison failed: '+type(exc).__name__)
            elif grp=='mfds':
                audit['rss_crosscheck']={'status':'not_configured'}
        if key=='medicaltimes' and not records and pages and status!='failed':
            if any('확인 필요' in x for x in issues):
                pass
            elif undated:
                issues.append('확인 필요: 날짜를 읽지 못한 기사가 있어 기간 안 기사인지 확정할 수 없습니다.')
            else:
                issues.append('정상 0건: 읽은 페이지에 수집 기간 안 기사가 없습니다.')
        if undated:issues.append(f'{undated} entries have no reliably parsed date; date coverage needs review')
    except Exception as exc:
        label='조회 실패: ' if key=='medicaltimes' and pages==0 else ''
        issues.append(label+type(exc).__name__+': '+str(exc)[:260]);status='failed' if pages==0 else 'partial'
    # Preserve usable earlier pages even if a subsequent page or cross-check fails.
    stats={'new':0,'unchanged':0,'changed':0}
    item_ids=[save_item(con,item,stats=stats) for item in records]
    con.commit()
    audit.update(issues=issues,duplicate_rows=duplicate_rows,undated=undated,save_counts=stats,truncated=truncated)
    log_run(con,key,start,end,status,pages,len(records),audit,edition_id=edition_id)
    return {'source':key,'status':status,'pages':pages,'records':len(records),'item_ids':item_ids,
            'duplicate_rows':duplicate_rows,'undated':undated,'save_counts':stats,'truncated':truncated,
            'max_records':max_records,
            'rss_crosscheck':audit.get('rss_crosscheck'), 'issues':issues}


def import_snapshot(con,payload,source='historical_sample'):
    """Imports prior 892-derived 7-record sample as unverified historical fixture."""
    data=payload.get('records') if isinstance(payload,dict) else payload
    if not isinstance(data,list):raise ValueError('Expected records array')
    n=0
    for r in data:
        url=r.get('original_url') or r.get('url')
        if not url or not r.get('title'):continue
        cat=r.get('category') or 'unclassified'
        group='mfds' if cat.startswith('mfds.') else ('industry' if cat.startswith('industry.') else 'company')
        # preserve original IDs and summaries, but not claim that the source was rechecked
        item={'id':r.get('id'), 'source_key':source,'source_group':group,'section':cat,
              'url':url,'title':r['title'],'published_at':r.get('published_at'),
              'summary_source':r.get('summary') or '',
              'verification':'historical_fixture_not_rechecked',
              'relevance':'review_needed','mandatory':group=='mfds',
              'original_metadata':{'fixture_source':source,'original_verification':r.get('verification')}}
        save_item(con,item);n+=1
    con.commit()
    log_run(con,source,None,None,'partial',0,n,{'import_type':'historical_fixture','not_a_live_collection':True})
    return n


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

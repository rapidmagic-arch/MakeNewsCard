"""미리보기·확정 출력: 뉴스레터 HTML 렌더링."""
from html import escape
from pathlib import Path
import re
from urllib.parse import urlsplit, parse_qs
from bs4 import BeautifulSoup
from meditip.core.db import edition_rows,get_edition
from meditip.collect.source_links import resolve_source_link, approval_search_url
from meditip.core.metadata_quality import strip_rank_prefix

GROUPS={'mfds.guides':'공무원지침서/민원인안내서',
        'mfds.regulations':'입법·행정예고 / 제개정고시 / 법령',
        'mfds.press':'보도자료','mfds.notices':'공지/공고',
        'industry.policy':'정책','industry.market':'시장',
        'industry.global':'글로벌','industry.rnd':'연구/개발','industry.unclassified':'미분류 · 담당자 검토 필요'}


def txt(x):return escape(str(x or ''))

def effective(row,key):
    if key=='title':return row.get('title_override') if row.get('title_override') is not None else strip_rank_prefix(row['title'])
    if key=='summary':
        return (row.get('summary_override') if row.get('summary_override') is not None else
                row.get('summary_source',''))
    if key=='section':return row.get('section_override') or row['section']
    return row.get(key)

def link(x):
    from urllib.parse import urlsplit
    url,_=resolve_source_link(x)
    if urlsplit(url).scheme not in ('http','https'):return txt(effective(x,'title'))
    return f'<a style="color:#1c3854;text-decoration:underline" target="_blank" rel="noopener" href="{escape(url,quote=True)}">{txt(effective(x,"title"))}</a>'

def _headline_key(row):
    title=re.sub(r'\s+',' ',row.get('title') or '').strip()
    # 중복 판정에서는 순위 숫자를 길이와 무관하게 떼어낸다('10 같은 기사').
    title=re.sub(r'^\d{1,2}\s+(?![년월일개명건차위배억만원가지개월주시간분초품목종곳대호%])','',title)
    title=strip_rank_prefix(title).casefold()
    if title and row.get('published_at'):
        return ('headline',row['published_at'],title)
    if title:
        return ('headline',title)
    return None

def _display_identity(row):
    url=urlsplit(row.get('url') or '')
    if row.get('source_group')=='mfds' and url.hostname=='www.mfds.go.kr':
        board=re.search(r'/brd/m_(\d+)/view\.do$',url.path)
        seq=parse_qs(url.query).get('seq',[None])[0]
        if board and seq:return ('mfds',board.group(1),seq)
    # 승인·허가 자료의 URL은 항목별 주소가 아니라 공유 목록 주소라
    # 식별자로 쓰면 서로 다른 항목이 하나로 합쳐진다. 원본 식별자를 쓴다.
    if row.get('source_group') in ('clinical','treatment','drug'):
        if row.get('source_id'):return ('approval',row['source_id'])
        return _headline_key(row) or ('id',row['id'])
    # 같은 원문 URL이면 수집원·날짜 표기가 달라도 같은 기사다.
    # 검색·목록처럼 여러 항목이 공유하는 URL은 식별자로 쓰지 않는다.
    if url.scheme in ('http','https') and url.hostname and not re.search(
            r'(search|list|List)\.(do|html)$|/searchClinic$|/pbp/CCB',url.path):
        query='&'.join(sorted(q for q in url.query.split('&')
                               if q and not q.lower().startswith(('utm_','fbclid=','gclid='))))
        return ('url',url.hostname.lower(),url.path.rstrip('/'),query)
    return _headline_key(row) or ('id',row['id'])

def _identity_keys(row,cross_section=False):
    """한 행이 가진 식별 키 전부. 섹션 간 중복은 URL이 달라도
    제목+날짜가 같으면 같은 기사로 본다. 같은 목록 안에서는
    동일 제목의 다른 언론사 기사를 합치지 않는다."""
    keys={_display_identity(row)}
    # 원본 식별자가 있는 승인 자료는 같은 제품·날짜의 별도 건을 합치지 않는다.
    if cross_section and not (row.get('source_group') in ('clinical','treatment','drug') and row.get('source_id')):
        headline=_headline_key(row)
        if headline:keys.add(headline)
    return keys


def dedupe_sections(*sections):
    """우선순위 순서의 섹션 목록에서 이미 나온 기사를 뒤 섹션에서 제거한다.

    같은 기사가 주요 뉴스·회사 소식·상세 목록·승인 목록에 겹쳐 한 호에
    두 번 나오지 않게 한다. 담당자가 양쪽에 넣은 경우와 자동 포함이
    겹친 경우를 플래그만으로 구분할 수 없어, 앞 섹션 하나만 남긴다.
    """
    seen=set();result=[]
    for items in sections:
        kept=[]
        for row in items:
            keys=_identity_keys(row,cross_section=True)
            if keys & seen or row['id'] in seen:continue
            seen|=keys;seen.add(row['id']);kept.append(row)
        result.append(kept)
    return result


def unique_for_display(items):
    seen=set()
    for row in items:
        key=_display_identity(row)
        if key in seen:continue
        seen.add(key)
        yield row


MFDS_BOARD_SECTION={
    '1059':'mfds.guides','1060':'mfds.guides',
    '209':'mfds.regulations','207':'mfds.regulations','203':'mfds.regulations',
    '99':'mfds.press','74':'mfds.notices','76':'mfds.notices',
}


def mfds_unique_sectioned(rows):
    groups={}
    for row in rows:
        if not row['include_detail'] or row['source_group']!='mfds':continue
        key=_display_identity(row)
        groups.setdefault(key,[]).append(row)
    for variants in groups.values():
        def priority(row):
            canonical=_display_identity(row)
            board=canonical[1] if canonical[0]=='mfds' else None
            actual=MFDS_BOARD_SECTION.get(board)
            return (int(bool(row.get('section_override'))),
                    int(bool(actual) and row['section']==actual),
                    int(bool(row['mandatory'])))
        row=max(variants,key=priority)
        board_id=_display_identity(row)
        expected=MFDS_BOARD_SECTION.get(board_id[1]) if board_id[0]=='mfds' else None
        section=row.get('section_override') or expected or row['section']
        yield row,section


SOURCE_NAMES={'dailypharm':'데일리팜','medisobizanews':'메디소비자뉴스','medicaltimes':'메디칼타임즈','kpanews':'약사공론','yakup':'약업신문','company_manual':'메디팁 등록 자료'}

def source_name(row):
    if row.get('source_group')=='company':
        import json
        return (json.loads(row.get('original_metadata') or '{}').get('publisher') or SOURCE_NAMES.get(row['source_key'],row['source_key']))
    return SOURCE_NAMES.get(row['source_key'],row['source_key'])

def company_cards(items):
    cards=[]
    for x in unique_for_display(items):
        summary=txt(effective(x,'summary'))
        cards.append('<tr><td data-record-id="'+txt(x['id'])+'" style="padding:10px;border:1px solid #d3dce5;font:13px/1.6 Malgun Gothic,Arial,sans-serif">'+link(x)+'<br><span style="font-size:11px;color:#526477">'+txt(source_name(x))+'</span>'+('<p style="margin:4px 0">'+summary+'</p>' if summary else '')+'</td></tr>')
    return '<table role="presentation" width="100%" cellspacing="0" cellpadding="0">'+''.join(cards)+'</table>' if cards else ''

def list_html(items,group,final=False):
    res=[]
    for x in unique_for_display(items):
        if group=='mfds':
            # 날짜+제목: 제목이 길어 줄바꿈돼도 두 번째 줄이 제목 시작 위치에 맞는다.
            label=txt(x.get('published_at') or '날짜 미확인')
            res.append('<table role="presentation" cellspacing="0" cellpadding="0" style="border-collapse:collapse" data-record-id="'+txt(x['id'])+'"><tr>'
                       '<td valign="top" style="padding:2px 8px 2px 0;line-height:1.45;font-size:12px;white-space:nowrap">'+label+'</td>'
                       '<td valign="top" style="padding:2px 0;line-height:1.45;font-size:12px;overflow-wrap:anywhere">'+link(x)+'</td></tr></table>')
        else:
            label=txt(source_name(x))
            res.append('<span style="display:block;padding:2px 0;line-height:1.45;font-size:12px;overflow-wrap:anywhere" data-record-id="'+txt(x['id'])+'">'
                       +label+'　'+link(x)+'</span>')
    return ''.join(res)

def group_html(rows,group,final=False,exclude=()):
    parts=[]
    mfds_items=list(mfds_unique_sectioned(rows)) if group=='mfds' else []
    keys=[x for x in GROUPS if x.startswith(group+'.') and x!='industry.unclassified']
    if group=='industry' and any(x['include_detail'] and effective(x,'section')=='industry.unclassified' for x in rows):
        keys.append('industry.unclassified')
    for key in keys:
        items=([x for x,section in mfds_items if section==key] if group=='mfds'
               else [x for x in rows if x['include_detail'] and effective(x,'section')==key])
        items=dedupe_sections(exclude,items)[1]
        if not items: continue
        parts.append('<span style="display:block;margin:15px 0 7px;color:#2980b9;font-size:16px;font-weight:bold">'+txt(GROUPS[key])+'</span>')
        parts.append(list_html(items,group,final))
    return ''.join(parts)

def approval_table(items,kind,final=False,exclude=()):
    """승인·허가 섹션은 상세 표가 아니라 제목 링크 리스트로 출력한다."""
    import json
    items=dedupe_sections(exclude,list(items))[1]
    if not items:return ''
    parts=['<table role="presentation" cellspacing="0" cellpadding="0" style="border-collapse:collapse;margin:6px 0;font:12px/1.7 Malgun Gothic,Arial,sans-serif">']
    shown_lines=set()
    for r in items:
        meta=json.loads(r.get('original_metadata') or '{}')
        raw=meta.get('approval_row') or meta.get('csv_row') or {}
        url,link_kind=resolve_source_link(r)
        title=(raw.get('임상시험제목') or raw.get('임상시험 제목')) if kind=='clinical' else None
        title=title or raw.get('제품명') or raw.get('품목명') or r['title']
        date=r.get('published_at') or ''
        # 접수번호가 달라도 날짜+제목이 같으면 화면에는 같은 줄이 두 번 나온다.
        # 링크 목록에서는 한 줄만 남긴다.
        # 공백·구두점 표기만 다른 같은 줄도 한 줄로 합친다.
        line=(str(date)[:10],re.sub(r'[^0-9a-z가-힣]+','',str(title).casefold()))
        if line in shown_lines:continue
        shown_lines.add(line)
        label=txt(title)
        if url:
            label='<a style="color:#1c3854;text-decoration:underline" target="_blank" rel="noopener" href="'+escape(url,quote=True)+'">'+label+'</a>'
        # 날짜+제목: 줄바꿈된 두 번째 줄이 제목 시작 위치에 맞는다.
        parts.append('<tr><td valign="top" style="padding:0 8px 0 0;white-space:nowrap">'+txt(date)+'</td>'
                     '<td valign="top" style="overflow-wrap:anywhere">'+label+'</td></tr>')
    parts.append('</table>')
    return ''.join(parts)


def top_output_rows(rows, target):
    """Rank selected candidates, preserve decisions, and cap unique output."""
    ranked = sorted((r for r in rows if r['top_selected']),
                    key=lambda r: (r['top_rank'] if r['top_rank'] is not None else 9999, r['id']))
    return list(unique_for_display(ranked))[:max(0, int(target))]


def top_table(items):
    items=list(unique_for_display(items))
    if not items:return ''
    result=['<table role="presentation" width="100%" border="0" cellspacing="0" cellpadding="0" style="border-collapse:collapse">']
    for i in range(0,len(items),2):
        result.append('<tr>')
        for x in items[i:i+2]:
            summary=txt(effective(x,'summary'))
            result.append('<td width="50%" valign="top" style="padding:5px">'
                          '<div data-record-id="'+txt(x['id'])+'" style="border:1px solid #d3dce5;padding:11px;font:13px/1.6 Malgun Gothic,Arial,sans-serif;overflow-wrap:anywhere">'
                          +link(x)+'<br><span style="font-size:11px;color:#526477">'+txt(source_name(x))+'</span>'
                          + ('<p style="margin:7px 0 0;color:#343b45;font-size:12px">'+summary+'</p>' if summary else '')+'</div></td>')
        if i+1>=len(items):result.append('<td width="50%"></td>')
        result.append('</tr>')
    result.append('</table>')
    return ''.join(result)

def render(con,edition_id,template_path,final=False,preview=False,template_id=None):
    from meditip.preview.mail_templates import validate_template_id, render_outlook_cards
    edition=get_edition(con,edition_id)
    selected=validate_template_id(template_id or edition.get('template_id') or 'classic')
    if selected=='outlook_cards':
        return render_outlook_cards(con,edition_id,final=final,preview=preview)
    from meditip.edit.edit import company_output_rows
    rows=edition_rows(con,edition_id)
    publish_view=final or preview
    if publish_view:
        # AI summaries are proposals until saved explicitly by a human.
        for row in rows:
            if row.get('summary_override') is None:
                row['ai_summary']=None
    tops,company=dedupe_sections(top_output_rows(rows, edition['top_target']),
                                  company_output_rows(rows))
    shown=tops+company
    soup=BeautifulSoup(Path(template_path).read_text(encoding='utf-8'),'html.parser')
    from meditip.settings.settings import get_branding, default_banner, default_footer, contact_lines
    branding=get_branding(con)
    for slot,src,width in (('logo',branding.get('logo',''),320),('banner',branding.get('banner') or default_banner(template_path),800),('footer',branding.get('footer') or default_footer(template_path),800)):
        node=soup.select_one('[data-image-slot="'+slot+'"]')
        if node is not None and src:
            img=soup.new_tag('img',src=src,alt='MEDiTIP 뉴스레터 '+('MVP 이미지' if slot=='banner' and not branding.get('banner') else slot),width=str(width))
            img['style']='display:block;width:100%;max-width:'+str(width)+'px;height:auto;border:0'
            node.clear()
            node.append(img)
    if not branding.get('logo') and not branding.get('banner') and default_banner(template_path):
        logo=soup.select_one('[data-image-slot="logo"]')
        if logo:logo.clear()
    contact=soup.select_one('[data-contact-slot]')
    if contact:
        contact.clear()
        heading=soup.new_tag('strong')
        heading['style']='font-size:14px;color:#153b62'
        heading.string='MEDiTIP 뉴스레터 · 의약품 시장 정보 제공'
        contact.append(heading)
        for line in contact_lines(branding):
            contact.append(soup.new_tag('br'))
            # Preserve normal text when an address/contact is changed; never bake it into an image.
            contact.append(line)
    first=soup.select_one('#i8voq4');second=soup.select_one('#icsna')
    if not first or not second:raise ValueError('Original 892 TOP layout markers not found')
    if tops:
        first.replace_with(BeautifulSoup(top_table(tops),'html.parser'))
    else:
        # 주요 뉴스가 없으면 빈 카드 박스가 남지 않게 컨테이너째 제거한다.
        container=first.find_parent(id='i4iie') or first.parent
        (container or first).decompose()
    second.decompose()
    mfds_html=group_html(rows,'mfds',publish_view,exclude=shown)
    mfds_shown=[x for x,_section in mfds_unique_sectioned(rows)]
    industry_html=group_html(rows,'industry',publish_view,exclude=shown+mfds_shown)
    replacements={
       'company_news':company_cards(company),
       'mfds_all':mfds_html,
       'industry_all':industry_html}
    for name,content in replacements.items():
        node=soup.select_one('[data-slot="'+name+'"]')
        if not node:raise ValueError('Required HTML slot missing: '+name)
        node.clear()
        if content:node.append(BeautifulSoup(content,'html.parser'))
    title=soup.title
    issue_label=('제'+edition['issue_number']+'호') if edition.get('issue_number') else edition['title']
    if not title and soup.head:
        title=soup.new_tag('title')
        soup.head.append(title)
    if title:title.string='MEDiTIP 뉴스레터 - '+issue_label+('' if final else ' [미확정 미리보기]' if preview else ' [검토용]')
    banner=soup.find(string=lambda s:s and 'MEDITIP MVP 테스트' in s)
    if banner:
        banner.replace_with(('MEDiTIP 뉴스레터 · '+issue_label) if publish_view else ('MEDiTIP 뉴스레터 편집 초안 · '+edition['title']+' · 외부 발송 금지'))
    approval_shown=list(shown)
    for slot, groups in (('clinical', ('clinical','treatment')), ('drug', ('drug',))):
        node=soup.select_one('[data-approval-slot="'+slot+'"]')
        if node is None:raise ValueError('Missing approval slot: '+slot)
        node.clear()
        for kind in groups:
            selected_rows=[r for r in rows if r['source_group']==kind and r['include_detail']]
            table=approval_table(selected_rows,kind,publish_view,exclude=approval_shown)
            if table:
                approval_shown+=selected_rows
                if kind=='treatment':
                    node.append(BeautifulSoup('<p style="color:#2980b9;font-weight:bold"><a style="color:inherit" target="_blank" rel="noopener" href="'+escape(approval_search_url('treatment',edition['period_start'],edition['period_end']),quote=True)+'">치료목적 사용승인</a></p>','html.parser'))
                node.append(BeautifulSoup(table,'html.parser'))
    for slot, heading in (('company-heading','이번 호 Meditip 주요 소식'),
                          ('industry-heading','한 주간 제약 산업 및 제도 업데이트')):
        node=soup.select_one('[data-heading-slot="'+slot+'"]')
        if node:
            node.clear()
            node.append(BeautifulSoup('<strong style="font: bold 19px Malgun Gothic,Arial,sans-serif;color:#2980b9">'+txt(heading)+'</strong>','html.parser'))
    # 내용이 없는 섹션은 제목·빈 박스째 결과물에서 뺀다(안내는 화면 밖 메시지).
    if not company:
        heading=soup.select_one('[data-heading-slot="company-heading"]')
        if heading:heading.decompose()
        slot=soup.select_one('[data-slot="company_news"]')
        if slot:slot.decompose()
    if not tops and not mfds_html and not industry_html:
        heading=soup.select_one('[data-heading-slot="industry-heading"]')
        if heading:heading.decompose()
    # 내용이 없는 섹션은 제목·빈 박스째 뺀다. 빈 슬롯만 지우면
    # 앞뒤 구분선이 붙어 빈 박스처럼 보이므로 구분선도 정리한다.
    for name in ('mfds_all','industry_all'):
        node=soup.select_one('[data-slot="'+name+'"]')
        if node is not None and not node.get_text(strip=True):
            node.decompose()
    for slot in ('clinical','drug'):
        node=soup.select_one('[data-approval-slot="'+slot+'"]')
        if node is not None and not node.get_text(strip=True):
            # 슬롯 앞의 섹션 제목·안내 문단까지 함께 뺀다.
            prev=node.find_previous_sibling()
            while prev is not None and prev.name in ('p','div') and not prev.select_one('[data-slot],[data-approval-slot]'):
                text=prev.get_text(' ',strip=True)
                if slot=='clinical' and ('임상시험승인현황' in text or not text):
                    gone=prev;prev=prev.find_previous_sibling();gone.decompose();continue
                if slot=='drug' and ('주간 허가현황' in text or '주간허가현황' in text or not text):
                    gone=prev;prev=prev.find_previous_sibling();gone.decompose();continue
                break
            node.decompose()
    def _is_divider(node):
        return (getattr(node,'name',None)=='div' and node.get('name')=='block'
                and not node.get_text(strip=True) and not node.find('img'))
    for node in list(soup.find_all('div')):
        if _is_divider(node):
            prev=node.find_previous_sibling()
            if prev is not None and _is_divider(prev):
                node.decompose()
    for slot_name in ('logo','banner','footer'):
        node=soup.select_one('[data-image-slot="'+slot_name+'"]')
        if node is not None and not node.find('img') and not node.get_text(strip=True):
            node.decompose()
    # Only original section headings, not the record-specific links inserted above.
    for anchor in soup.find_all('a',href=True):
        label=anchor.get_text(' ',strip=True)
        path=urlsplit(anchor['href']).path
        if path=='/searchClinic' and label=='임상시험승인현황' and (anchor.find('strong') or anchor.find_parent('strong')):
            anchor['href']=approval_search_url('clinical',edition['period_start'],edition['period_end'])
        elif path=='/pbp/CCBAE01' and anchor.find('strong') and '주간허가현황' in label:
            anchor['href']=approval_search_url('drug',edition['period_start'],edition['period_end'])
    # Original 892 issue date/number is historic; it must not imply a new issued newsletter.
    for t in list(soup.find_all(string=True)):
        val=str(t)
        if '892호' in val and '발간수기' in val:
            t.replace_with('MEDiTIP 뉴스레터 · '+issue_label)
        elif '11월' in val and '둘째 주' in val:
            if 'Meditip 주요' in val:
                t.replace_with('이번 호 Meditip 주요 소식')
            elif '산업' in val and '업데이트' in val:
                t.replace_with('제약 산업 및 제도 업데이트')
        elif 'Copyright2015' in val:
            t.replace_with('MEDiTIP 뉴스레터' if final else 'MEDiTIP · 편집용 템플릿 / 법인 정보 확인 필요')
    for a in soup.find_all('a',href=True):
        if a.get('href','').strip()=='#':
            a.decompose() if publish_view else a.replace_with(BeautifulSoup('<span style="color:#607588">'+txt(a.get_text(' ',strip=True))+' (발송 시스템에서 설정)</span>','html.parser'))
    if publish_view:
        for td in list(soup.select('td')):
            if '메일 수신을 원치 않으시면' in td.get_text(' ',strip=True):td.decompose()
        for t in list(soup.find_all(string=True)):
            if any(marker in str(t) for marker in ('[원본 로고 이미지','[원본 배너 이미지','[담당자 연락처]','[담당자 이메일]','[수신거부]','[unsubscription]')):
                t.replace_with('')
    # 미리보기 iframe 안에서 열리면 차단되므로 외부 링크는 전부 새 창으로 연다.
    # 메일 HTML에서도 원문을 새 창으로 여는 것이 같은 방식이다.
    for a in soup.find_all('a',href=True):
        if urlsplit(a['href']).scheme in ('http','https'):
            a['target']='_blank';a['rel']='noopener'
    publication=soup.select_one('[data-publication-slot]')
    if publication:
        period=edition['period_start']+' ~ '+edition['period_end']
        label=issue_label if edition.get('issue_number') or issue_label.replace(' ','')!=period.replace(' ','') else ''
        publication.string=' · '.join(x for x in (label, ('발행일 '+edition['publication_date']) if edition.get('publication_date') else '') if x)
    html=str(soup)
    if '{{' in html and '}}' in html:raise ValueError('Unresolved template slots remain')
    return html

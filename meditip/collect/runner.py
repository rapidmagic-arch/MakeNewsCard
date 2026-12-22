"""자료 수집 진입점: 식약처/언론 수집 실행과 기존 import 호환.

실제 파싱은 mfds(식약처), media(언론), approval(승인·허가),
common(공통)에 있다.
"""
import json
import re
import time
from datetime import datetime, timezone
from urllib.parse import parse_qs, urljoin, urlparse
import requests
from bs4 import BeautifulSoup
from meditip.collect.common import (ARTICLE_RE, DATE_RE, MAX_RECORDS_PER_SOURCE,
    ERROR_TEXT_LIMIT, MAX_RECORDS_LIMIT,
    MAX_SCAN_PAGES, PAGINATION_LABELS, PARSE_LABELS, SOURCE_PROFILES, UA,
    _known_list_url, _linked_title, _listed_date, _list_current_page,
    _list_form_url, _page_param, _page_query_url, _pagination_extra_params,
    _short_date_with_period_year, get, list_next_url, norm_date, parse_feed,
    read_timeout_for, source_profile, source_specs)
from meditip.collect.mfds import (_mfds_click_rows, _mfds_click_seq,
    mfds_canonical_link, mfds_list_url, mfds_post_key, mfds_rss_ids,
    mfds_rss_records)
from meditip.collect.media import (fetch_medicaltimes_detail, medicaltimes_article_id,
    medicaltimes_next_url, normalize_start_url, parse_medicaltimes_detail,
    parse_medicaltimes_list)
from meditip.collect.approval import import_approval_bytes, import_approval_csv
from meditip.core.db import log_run, save_item
from meditip.core.metadata_quality import strip_rank_prefix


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
        date,date_method=_listed_date(surrounding,mfds=source_group=='mfds',source_key=source_key,period=period)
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


def collect_source(con,spec,start,end,mode='board',max_records=MAX_RECORDS_PER_SOURCE,delay=0.3,session=None,edition_id=None):
    """Collect metadata; never label a limited or unverified scan as complete.

    Pages are followed until the period start is reached, keeping at most
    max_records newest in-range records per source. Approval sources use a
    separate official-total path and are not capped here.
    """
    if isinstance(max_records,bool) or not isinstance(max_records,int) or not 1<=max_records<=MAX_RECORDS_LIMIT:
        raise ValueError(f'max_records must be 1..{MAX_RECORDS_LIMIT}')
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
                r=get(session,url,domain,read_timeout=read_timeout_for(key,page));pages+=1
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
        issues.append(label+type(exc).__name__+': '+str(exc)[:ERROR_TEXT_LIMIT]);status='failed' if pages==0 else 'partial'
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

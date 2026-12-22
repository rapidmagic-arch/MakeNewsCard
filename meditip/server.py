"""Local editorial UI: collection jobs, SQLite decisions and HTML drafts.

Only configured sources can be collected.  Jobs run sequentially in one background
thread so the localhost editor can keep responding while network requests run.
"""
import json
import os
import re
import secrets
import threading
from datetime import date, datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlsplit, parse_qs, quote

import yaml

from .collect import collect_source, source_specs, import_approval_bytes, fetch_medicaltimes_detail
from .company import register_company, set_company_order
from .branding import public_branding, save_branding, get_branding, IMAGES, save_default_contact
from .managed_files import ManagedFiles, workspace_for_db, safe_stem
from .approval_live import fetch_approval, save_live_approval, ensure_single_approval_mode, SPECS as APPROVAL_SPECS
from .db import connect, edition_rows, ensure_edition, get_edition, log_run
from .edition import prepare, set_top_order, update_decision, bulk_industry, import_ai, repair_medicaltimes_metadata
from .render import render
from .mail_templates import TEMPLATES, validate_template_id
from .workflow import require_draft, confirm, confirmed_html, confirm_details, week_label, normalize_issue_number, issue_number_in_use
from .ai_review import review_payload, analyze, ask, configured as ai_configured
from .app_config import load_project_env
from .ui_assets import read_editor
from .source_links import resolve_source_link, approval_search_url, SEARCH
from .library import library_page, archived_html
from .review_groups import init_groups, list_groups, save_group, delete_group, with_groups


def _dates(start, end):
    if not all(isinstance(x, str) and re.fullmatch(r'\d{4}-\d{2}-\d{2}', x) for x in (start, end)):
        raise ValueError('Dates must use YYYY-MM-DD')
    first, last = date.fromisoformat(start), date.fromisoformat(end)
    if last < first or (last - first).days > 366:
        raise ValueError('Invalid collection period (maximum 367 calendar days)')
    return first, last


DIRECTSEND_ENV_KEYS = ('DIRECTSEND_ENABLED', 'DIRECTSEND_USERNAME', 'DIRECTSEND_API_KEY', 'DIRECTSEND_SENDER', 'DIRECTSEND_SENDER_NAME')

def _directsend_settings(workspace):
    values = {key: os.environ.get(key, '') for key in DIRECTSEND_ENV_KEYS}
    env_path = Path(workspace) / '.env'
    if env_path.is_file():
        for line in env_path.read_text(encoding='utf8').splitlines():
            if '=' in line and not line.lstrip().startswith('#'):
                key, value = line.split('=', 1)
                if key.strip() in values and not values[key.strip()]:
                    values[key.strip()] = value.strip().strip('"').strip("'")
    key = values['DIRECTSEND_API_KEY']
    return {'enabled': values['DIRECTSEND_ENABLED'].strip().lower() in ('1', 'true', 'yes', 'on'),
            'username': values['DIRECTSEND_USERNAME'], 'sender': values['DIRECTSEND_SENDER'],
            'sender_name': values['DIRECTSEND_SENDER_NAME'], 'key_configured': bool(key),
            'key_masked': ('••••' + key[-4:]) if len(key) >= 4 else ('••••' if key else '')}

def _save_directsend_settings(workspace, obj):
    fields = {'username': 'DIRECTSEND_USERNAME', 'api_key': 'DIRECTSEND_API_KEY',
              'sender': 'DIRECTSEND_SENDER', 'sender_name': 'DIRECTSEND_SENDER_NAME'}
    updates = {}
    if 'enabled' in obj:
        if not isinstance(obj['enabled'], bool):
            raise ValueError('다이렉트센드 설정값이 올바르지 않습니다.')
        updates['DIRECTSEND_ENABLED'] = '1' if obj['enabled'] else '0'
    for field, env_key in fields.items():
        value = obj.get(field)
        if value is None:
            continue
        if not isinstance(value, str) or len(value) > 500 or '\n' in value or '\r' in value:
            raise ValueError('다이렉트센드 설정값이 올바르지 않습니다.')
        value = value.strip()
        if field == 'api_key' and not value:
            continue  # 빈 입력은 기존 키 유지
        updates[env_key] = value
    if updates.get('DIRECTSEND_SENDER') and not re.fullmatch(r'[^@\s]+@[^@\s]+\.[^@\s]+', updates['DIRECTSEND_SENDER']):
        raise ValueError('발신자 이메일 형식이 올바르지 않습니다.')
    env_path = Path(workspace) / '.env'
    lines = env_path.read_text(encoding='utf8').splitlines() if env_path.is_file() else []
    seen = set()
    out = []
    for line in lines:
        key = line.split('=', 1)[0].strip() if '=' in line else ''
        if key in updates:
            out.append(key + '=' + updates[key]); seen.add(key)
        else:
            out.append(line)
    for key, value in updates.items():
        if key not in seen:
            out.append(key + '=' + value)
    env_path.write_text('\n'.join(out) + '\n', encoding='utf8')
    for key, value in updates.items():
        os.environ[key] = value
    return _directsend_settings(workspace)


def serve(db_path, template_path, editor_path, edition_id, port=8765,
          sources_path=None, editorial_path=None, workspace=None):
    token = secrets.token_urlsafe(32)
    root = Path(editor_path).resolve().parent
    workspace=Path(workspace).resolve() if workspace is not None else workspace_for_db(db_path)
    load_project_env(workspace)
    managed=ManagedFiles(workspace)
    for name in ('meditip-banner-hd.jpg','meditip-footer-hd.jpg','meditip-mvp-banner.jpg'):
        asset=root/'assets'/'newsletter'/name
        if asset.is_file():managed.save('branding/defaults',name,asset.read_bytes(),'.jpg')
    editor = read_editor(editor_path)
    editor_js = (root/'assets'/'editor.js').read_text(encoding='utf8')
    editor_css = (root/'assets'/'editor.css').read_text(encoding='utf8')
    sources_path = Path(sources_path or root/'config'/'sources.yaml')
    editorial_path = Path(editorial_path or root/'config'/'editorial.yaml')
    configured = {s['key']: s for s in source_specs(yaml.safe_load(sources_path.read_text(encoding='utf8')))}
    # Recompute only machine proposals for existing edition items on upgrade.
    # prepare() deliberately does not replace human choices or manually edited text.
    with connect(db_path) as con:
        editorial_defaults=yaml.safe_load(editorial_path.read_text(encoding='utf8')) or {}
        init_groups(con,editorial_defaults.get('industry_section_keywords'))
        branding=get_branding(con)
        for role in IMAGES:
            if branding.get(role):managed.brand_image(role,branding[role])
        if get_edition(con,edition_id)['status']=='draft':
            prepare(con, edition_id, with_groups(con,editorial_defaults))
    template_path = str(template_path)
    active = {'edition': edition_id}
    lock = threading.Lock()
    job = {'state': 'idle', 'results': [], 'processed': 0, 'total': 0, 'current': None,
           'error': None, 'edition_id': edition_id}
    ai_job = {'state':'idle','processed':0,'total':0,'error':None,'edition_id':edition_id}

    def job_snapshot():
        with lock:
            return json.loads(json.dumps(job, ensure_ascii=False))

    def run_collection(keys, mode, start, end, max_records, edition):
        try:
            collected_ids=[]
            with lock:
                job['new_edition_links']=None
            for key in keys:
                spec = configured[key]
                with lock:
                    job['current'] = key
                try:
                    # A separate SQLite connection per job; no connection is shared across threads.
                    with connect(db_path) as con:
                        result = collect_source(con, spec, start, end, mode, max_records=max_records, edition_id=edition)
                except Exception as exc:
                    result = {'source': key, 'status': 'failed', 'pages': 0, 'records': 0,
                              'issues': [type(exc).__name__ + ': ' + str(exc)[:200]]}
                    with connect(db_path) as con:
                        log_run(con, key, start, end, 'failed', 0, 0, {'mode': mode, 'issues': result['issues']}, edition_id=edition)
                # IDs are internal provenance, not browser progress logs.
                collected_ids.extend(result.pop('item_ids',[]))
                with lock:
                    job['results'].append(result)
                    job['processed'] += 1
            # Preserve existing manual editorial decisions; prepare updates only rule proposals.
            with connect(db_path) as con:
                rules = yaml.safe_load(editorial_path.read_text(encoding='utf8'))
                before={x['id'] for x in edition_rows(con,edition)}
                prepare(con, edition, with_groups(con,rules), extra_ids=collected_ids)
                after={x['id'] for x in edition_rows(con,edition)}
                with lock:
                    job['new_edition_links']=len(after-before)
            with lock:
                job['state'] = 'finished'
        except Exception as exc:
            with lock:
                job['state'] = 'failed'
                job['error'] = type(exc).__name__ + ': ' + str(exc)[:200]
        finally:
            with lock:
                job['current'] = None
                job['finished_at'] = datetime.now(timezone.utc).isoformat(timespec='seconds')

    def run_approval(kinds, edition):
        """One shared progress job; each requested category succeeds or fails independently."""
        linked=0
        try:
            for kind in kinds:
                key='official_live_'+kind
                with lock:job['current']=key
                try:
                    with connect(db_path) as con:
                        ed=require_draft(con,edition)
                        ensure_single_approval_mode(con,kind,ed,'live')
                    result=fetch_approval(kind,ed['period_start'],ed['period_end'])
                    with lock, connect(db_path) as con:
                        ed=require_draft(con,edition)
                        before={x['id'] for x in edition_rows(con,edition)}
                        detail=save_live_approval(con,kind,ed,result)
                        rules=yaml.safe_load(editorial_path.read_text(encoding='utf8'))
                        prepare(con,edition,with_groups(con,rules))
                        after={x['id'] for x in edition_rows(con,edition)}
                        log_run(con,key,ed['period_start'],ed['period_end'],'success',
                                detail['pages'],detail['records'],{'method':'official_public_list',**detail},edition_id=edition)
                        linked+=len(after-before)
                    outcome={'source':key,'status':'success',**detail}
                except Exception as exc:
                    error=(str(exc) if isinstance(exc,ValueError) else '공식 사이트 조회 중 오류가 발생했습니다. 잠시 후 다시 시도해 주세요.')[:220]
                    with connect(db_path) as con:
                        ed=get_edition(con,edition)
                        log_run(con,key,ed['period_start'],ed['period_end'],'failed',0,0,
                                {'method':'official_public_list','error':error},edition_id=edition)
                    outcome={'source':key,'status':'failed','records':0,'issues':[error]}
                with lock:
                    job['results'].append(outcome)
                    job['processed']+=1
                    job['new_edition_links']=linked
            with lock:
                successes=sum(x['status']=='success' for x in job['results'])
                job.update(state='finished' if successes else 'failed',error=None if successes else '모든 승인·허가 자료 조회 실패')
        except Exception as exc:
            with lock:job.update(state='failed',error=type(exc).__name__+': '+str(exc)[:220])
        finally:
            with lock:
                job['current']=None
                job['finished_at']=datetime.now(timezone.utc).isoformat(timespec='seconds')

    def run_ai_review(payload, edition):
        try:
            proposal = analyze(payload)
            with connect(db_path) as con:
                if review_payload(con,edition,[x['id'] for x in payload['items']])['input_sha256'] != payload['input_sha256']:
                    raise ValueError('AI 분석 중 원본 후보가 바뀌었어. 다시 분석해.')
                import_ai(con, edition, proposal)
            with lock:
                ai_job.update(state='finished',processed=len(proposal['items']),
                              result_count=len(proposal['items']))
        except Exception as exc:
            with lock:
                ai_job.update(state='failed',error=f'{type(exc).__name__}: {str(exc)[:230]}')
        finally:
            with lock:
                ai_job['finished_at']=datetime.now(timezone.utc).isoformat(timespec='seconds')

    class Handler(BaseHTTPRequestHandler):
        def _respond(self, status, body, content_type='application/json; charset=utf-8', download=None):
            if isinstance(body, str):
                body = body.encode('utf8')
            self.send_response(status)
            self.send_header('Content-Type', content_type)
            self.send_header('Content-Length', str(len(body)))
            self.send_header('X-Content-Type-Options', 'nosniff')
            self.send_header('Referrer-Policy', 'no-referrer')
            self.send_header('Cache-Control', 'no-store')
            self.send_header('Content-Security-Policy',
                             "default-src 'self'; img-src 'self' data:; style-src 'self' 'unsafe-inline'; script-src 'self' 'unsafe-inline'; base-uri 'none'; form-action 'self'")
            if download:
                fallback=download.encode('ascii','replace').decode('ascii').replace('?','_')
                disposition=f'attachment; filename="{fallback}"'
                if fallback!=download:disposition+="; filename*=UTF-8''"+quote(download,safe='')
                self.send_header('Content-Disposition',disposition)
            self.end_headers()
            self.wfile.write(body)

        def _json(self, obj, status=200):
            self._respond(status, json.dumps(obj, ensure_ascii=False).encode('utf8'))

        def _local_host(self):
            return self.headers.get('Host', '') in (f'127.0.0.1:{port}', f'localhost:{port}')

        def do_GET(self):
            if not self._local_host():
                self._json({'error': 'Localhost only'}, 403)
                return
            p = urlsplit(self.path).path
            if (p.startswith('/export/') or (p=='/api/library/html' and parse_qs(urlsplit(self.path).query).get('download')==['1'])) and self.headers.get('Sec-Fetch-Site')=='cross-site':
                self._json({'error':'Cross-site export not allowed'},403)
                return
            try:
                if p == '/':
                    self._respond(200, editor.replace('__LOCAL_TOKEN__', token), 'text/html; charset=utf-8')
                    return
                if p == '/assets/editor.css':
                    self._respond(200,editor_css,'text/css; charset=utf-8')
                    return
                if p == '/assets/editor.js':
                    self._respond(200,editor_js,'application/javascript; charset=utf-8')
                    return
                cover_match=re.fullmatch(r'/assets/covers/month-(0[1-9]|1[0-2])-week-(0[1-4])\.svg',p)
                if cover_match:
                    cover_path=root/'assets'/'covers'/('month-'+cover_match.group(1)+'-week-'+cover_match.group(2)+'.svg')
                    if cover_path.is_file():
                        self._respond(200,cover_path.read_bytes(),'image/svg+xml')
                        return
                    self._json({'error':'Cover not found'},404)
                    return
                if p == '/api/edition':
                    with connect(db_path) as con:
                        edition = get_edition(con, active['edition'])
                        items = edition_rows(con, active['edition'])
                        from .render import top_output_rows
                        top_output_ids=[x['id'] for x in top_output_rows(items,edition['top_target'])]
                        if edition['status']=='confirmed':
                            frozen=con.execute('SELECT raw_json FROM edition_confirmations WHERE edition_id=?',(active['edition'],)).fetchone()
                            snapshot=json.loads(frozen['raw_json']) if frozen else {}
                            top_output_ids=snapshot.get('top_output_ids')
                            if isinstance(snapshot.get('items'),list):items=snapshot['items']
                        # Never mix historic global runs or other editions into current counters.
                        runs = [dict(r) for r in con.execute(
                            'SELECT * FROM runs WHERE edition_id=? ORDER BY id DESC LIMIT 200', (active['edition'],))]
                        total_runs = con.execute('SELECT COUNT(*) FROM runs WHERE edition_id=?', (active['edition'],)).fetchone()[0]
                        undated = sum(not item.get('published_at') and item.get('source_group')!='company' for item in items)
                        out_of_period = sum(bool(item.get('published_at')) and item.get('source_group')!='company' and
                           not edition['period_start'] <= item['published_at'] <= edition['period_end'] for item in items)
                        confirmation = confirm_details(con,active['edition'])
                        for item in items:
                            item['original_url'],item['original_link_kind']=resolve_source_link(item)
                        approval_links={kind:approval_search_url(kind,edition['period_start'],edition['period_end']) for kind in SEARCH}
                    self._json({'edition': edition, 'items': items, 'runs': runs,
                                'confirmation':confirmation,'top_output_ids':top_output_ids,'approval_links':approval_links,
                                'week_label':week_label(edition['period_start'],edition['period_end']),
                                'run_total':total_runs,'undated_count':undated,
                                'out_of_period_count':out_of_period})
                    return
                if p == '/api/library':
                    params=parse_qs(urlsplit(self.path).query)
                    status=params.get('status',['confirmed'])[0]
                    query=params.get('q',[''])[0]
                    page=int(params.get('page',['1'])[0])
                    with connect(db_path) as con:
                        data=library_page(con,status,query,page,12)
                    self._json(data)
                    return
                if p == '/api/library/html':
                    params=parse_qs(urlsplit(self.path).query)
                    eid=params.get('edition_id',[''])[0]
                    with connect(db_path) as con:
                        html=archived_html(con,eid)
                    if html is None:
                        self._json({'error':'확정된 뉴스레터가 없거나 접근할 수 없어.'},404)
                    else:
                        filename='newsletter_archive.html' if params.get('download',['0'])[0]=='1' else None
                        if filename:managed.export_file(eid,'confirmed','newsletter',html,'.html')
                        self._respond(200,html,'text/html; charset=utf-8',download=filename)
                    return
                if p == '/api/editions':
                    with connect(db_path) as con:
                        editions=[dict(row) for row in con.execute('SELECT id,title,period_start,period_end,status,issue_number,confirmed_at FROM editions ORDER BY created_at DESC,id DESC')]
                    self._json({'active':active['edition'],'editions':editions})
                    return
                if p == '/api/templates':
                    self._json({'templates':[{'id':key,'label':label} for key,label in TEMPLATES.items()]})
                    return
                if p == '/api/settings':
                    with connect(db_path) as con:
                        ed=get_edition(con,active['edition'])
                        groups=list_groups(con)
                        branding=public_branding(con)
                    editorial=yaml.safe_load(editorial_path.read_text(encoding='utf8'))
                    self._json({'sources':[{'key':v['key'],'group':v['group'],'url':v['url'],'label':v.get('label',''),'pagination':v.get('pagination',''),'parse':v.get('parse','')} for v in configured.values()],
                                'interest_terms':editorial.get('interest_terms',[]),
                                'industry_section_keywords':editorial.get('industry_section_keywords',{}),
                                'review_groups':groups,'branding':branding,'managed_files':managed.info(),
                                'top_target':ed['top_target'],'ai_api_available':ai_configured(),
                                'config_files':['config/sources.yaml','config/editorial.yaml'],'directsend':_directsend_settings(workspace)})
                    return
                if p == '/api/review-groups':
                    with connect(db_path) as con:
                        self._json({'groups':list_groups(con)})
                    return
                if p == '/api/ai/job':
                    with lock:
                        self._json(json.loads(json.dumps(ai_job,ensure_ascii=False)))
                    return
                if p == '/api/sources':
                    self._json({'sources': [{
                        'key': x['key'], 'group': x['group'], 'method': x['method'],
                        'url': x['url'], 'label': x.get('label',''), 'pagination': x.get('pagination',''), 'parse': x.get('parse',''), 'rss_available': bool(x.get('rss_id') or x.get('rss_ids')),
                        'rights_check_required': bool(x.get('rights_check_required'))
                    } for x in configured.values()]})
                    return
                if p == '/api/collection':
                    self._json(job_snapshot())
                    return
                if p in ('/export/html','/preview/html'):
                    eid=active['edition']
                    with connect(db_path) as con:
                        html = confirmed_html(con,eid)
                        frozen=html is not None
                        if not frozen:
                            html = render(con,eid,template_path,preview=(p == '/preview/html'))
                    if p == '/export/html':managed.export_file(eid,'confirmed' if frozen else 'draft','newsletter',html,'.html')
                    self._respond(200, html, 'text/html; charset=utf-8',
                                  download=f'newsletter_{safe_stem(eid)}.html' if p == '/export/html' else None)
                    return
                if p == '/export/directsend':
                    eid=active['edition']
                    with connect(db_path) as con:
                        from .mail_templates import render_directsend
                        frozen=confirmed_html(con,eid) is not None
                        html=render_directsend(con,eid,final=frozen)
                    managed.export_file(eid,'confirmed' if frozen else 'draft','directsend',html,'.html')
                    self._respond(200, html, 'text/html; charset=utf-8',
                                  download=f'directsend_{safe_stem(eid)}.html')
                    return
                if p == '/export/snapshot':
                    eid=active['edition']
                    with connect(db_path) as con:
                        row=con.execute('SELECT raw_json FROM edition_confirmations WHERE edition_id=?',(eid,)).fetchone()
                    if not row:
                        self._json({'error':'확정본이 없어.'},404)
                    else:
                        managed.export_file(eid,'confirmed','snapshot',row['raw_json'],'.json')
                        self._respond(200,row['raw_json'],'application/json; charset=utf-8',
                                      download=f'confirmed_{safe_stem(eid)}.json')
                    return
                if p == '/export/ai':
                    eid=active['edition']
                    with connect(db_path) as con:
                        payload=review_payload(con,eid)
                    body=json.dumps(payload,ensure_ascii=False,indent=2)
                    managed.export_file(eid,'ai','candidates',body,'.json')
                    self._respond(200,body,'application/json; charset=utf-8',download=f'ai_candidates_{safe_stem(eid)}.json')
                    return
                if p == '/export/json':
                    eid=active['edition']
                    with connect(db_path) as con:
                        obj = {'edition': get_edition(con,eid),'items':edition_rows(con,eid)}
                        frozen=con.execute('SELECT raw_json FROM edition_confirmations WHERE edition_id=?',(eid,)).fetchone()
                    if frozen:
                        snapshot=json.loads(frozen['raw_json'])
                        obj={'edition':snapshot['edition'],'items':snapshot['items']}
                    body=json.dumps(obj,ensure_ascii=False,indent=2)
                    managed.export_file(eid,'confirmed' if frozen else 'draft','data',body,'.json')
                    self._respond(200,body,'application/json; charset=utf-8',download=f'newsletter_{safe_stem(eid)}.json')
                    return
                self._json({'error': 'Not found'}, 404)
            except OSError:
                self._json({'error':'관리 파일 저장 또는 읽기 실패 · 폴더 권한 및 여유 공간을 확인하세요.'},500)
            except (ValueError, KeyError, TypeError) as exc:
                self._json({'error': str(exc)}, 400)

        def do_POST(self):
            if not self._local_host():
                self._json({'error': 'Localhost only'}, 403)
                return
            if (self.headers.get('X-Local-Token') != token or
                    self.headers.get('Content-Type', '').split(';')[0].strip() != 'application/json'):
                self._json({'error': 'Unauthorized local edit'}, 403)
                return
            origin = self.headers.get('Origin', '')
            if origin and origin not in (f'http://127.0.0.1:{port}', f'http://localhost:{port}'):
                self._json({'error': 'Unexpected Origin'}, 403)
                return
            try:
                n = int(self.headers.get('Content-Length', '0') or 0)
                p = urlsplit(self.path).path
                max_payload = 4_200_000 if p == '/api/branding/save' else (4_000_000 if p == '/api/approval/import' else (1_500_000 if p == '/api/ai/import' else 100_000))
                if not 0 < n <= max_payload:
                    raise ValueError('Bad payload size')
                obj = json.loads(self.rfile.read(n))
                if not isinstance(obj, dict):
                    raise ValueError('JSON object required')
                p = urlsplit(self.path).path
                if p == '/api/files/open':
                    try:managed.open_folder()
                    except OSError as exc:raise ValueError('탐색기 실행 실패 · 경로 복사로 직접 열어 주세요.') from exc
                    self._json({'ok':True,'path':str(managed.root)})
                    return
                if p == '/api/collect':
                    keys = obj.get('sources')
                    mode = obj.get('method', 'board')
                    start, end = obj.get('start'), obj.get('end')
                    _dates(start, end)
                    if not isinstance(keys, list) or not keys or len(keys) > len(configured):
                        raise ValueError('Select one or more configured sources')
                    if any(not isinstance(k, str) or k not in configured for k in keys) or len(keys) != len(set(keys)):
                        raise ValueError('Unknown or duplicate source')
                    if mode not in ('rss', 'board'):
                        raise ValueError('Unknown collection method')
                    if mode == 'rss' and any(not (configured[k].get('rss_id') or configured[k].get('rss_ids')) or configured[k]['group'] != 'mfds' for k in keys):
                        raise ValueError('RSS is not configured for all selected sources')
                    max_records = obj.get('max_records', 60)
                    if isinstance(max_records, bool) or not isinstance(max_records, int) or not 1 <= max_records <= 500:
                        raise ValueError('수집원당 최대 건수는 1~500 사이의 정수여야 합니다.')
                    if any(configured[k]['group'] == 'industry' for k in keys) and obj.get('rights_acknowledged') is not True:
                        raise ValueError('Check media website access/usage conditions before collection')
                    with lock:
                        if job['state'] == 'running' or ai_job['state']=='running':
                            self._json({'error': 'Collection or analysis already running'}, 409)
                            return
                        with connect(db_path) as con:
                            edition = require_draft(con, active['edition'])
                        if (start, end) != (edition['period_start'], edition['period_end']):
                            raise ValueError(f'Collection period {start} ~ {end} differs from the active edition period {edition["period_start"]} ~ {edition["period_end"]}. Select [이 기간으로 회차 생성·전환] first.')
                        job.clear()
                        job.update({'state': 'running', 'results': [], 'processed': 0,
                                    'total': len(keys), 'current': None, 'error': None,
                                    'edition_id': active['edition'], 'started_at': datetime.now(timezone.utc).isoformat(timespec='seconds')})
                        threading.Thread(target=run_collection,
                                         args=(list(keys), mode, start, end, max_records, active['edition']),
                                         daemon=True).start()
                    self._json(job_snapshot(), 202)
                    return
                if p == '/api/approval/collect':
                    kind=obj.get('kind')
                    if not isinstance(kind,str) or (kind!='all' and kind not in APPROVAL_SPECS):
                        raise ValueError('Unknown approval category')
                    kinds=list(APPROVAL_SPECS) if kind=='all' else [kind]
                    with lock:
                        if job['state']=='running' or ai_job['state']=='running':
                            self._json({'error':'현재 수집 또는 분석 작업 종료 후 실행하세요.'},409)
                            return
                        with connect(db_path) as con:
                            ed=require_draft(con,active['edition'])
                            if kind!='all':ensure_single_approval_mode(con,kind,ed,'live')
                        job.clear()
                        job.update(state='running',approval_kind=kind,results=[],processed=0,total=len(kinds),
                                   current='official_live_'+kinds[0],error=None,edition_id=ed['id'],
                                   started_at=datetime.now(timezone.utc).isoformat(timespec='seconds'))
                        threading.Thread(target=run_approval,args=(kinds,ed['id']),daemon=True).start()
                    self._json(job_snapshot(),202)
                    return
                if p == '/api/article/recheck':
                    item_id=obj.get('item_id')
                    if not isinstance(item_id,str):raise ValueError('Select an article')
                    with lock, connect(db_path) as con:
                        if job['state']=='running' or ai_job['state']=='running':
                            raise ValueError('수집 또는 분석 작업 종료 후 재확인하세요.')
                        ed=require_draft(con,active['edition'])
                        row=next((x for x in edition_rows(con,ed['id']) if x['id']==item_id),None)
                        if row is None or row['source_key']!='medicaltimes':
                            raise ValueError('현재 초안의 메디칼타임즈 기사만 지원합니다.')
                    # Network request outside the write lock; verify state again before writing.
                    metadata=fetch_medicaltimes_detail(row['url'])
                    with lock, connect(db_path) as con:
                        if active['edition']!=ed['id'] or job['state']=='running' or ai_job['state']=='running':
                            raise ValueError('작업 회차 또는 수집 상태가 변경되었습니다. 다시 확인하세요.')
                        rules=yaml.safe_load(editorial_path.read_text(encoding='utf8'))
                        result=repair_medicaltimes_metadata(con,ed['id'],item_id,row['content_sha'],metadata,with_groups(con,rules))
                    self._json({'ok':True,**result})
                    return
                if p == '/api/edition/select':
                    target=obj.get('edition_id')
                    if not isinstance(target,str):raise ValueError('Select an edition')
                    with lock:
                        if job['state']=='running' or ai_job['state']=='running':
                            self._json({'error':'작업 중에는 회차를 전환할 수 없어.'},409)
                            return
                        with connect(db_path) as con:get_edition(con,target)
                        active['edition']=target
                    self._json({'ok':True,'edition_id':target})
                    return
                if p == '/api/edition/template':
                    chosen=validate_template_id(obj.get('template_id'))
                    with connect(db_path) as con:
                        require_draft(con,active['edition'])
                        con.execute('UPDATE editions SET template_id=? WHERE id=?',
                                    (chosen,active['edition']))
                        con.commit()
                    self._json({'ok':True,'template_id':chosen})
                    return
                if p == '/api/confirm':
                    if obj.get('acknowledged') is not True:
                        raise ValueError('확정 전 데이터 검토 및 출력 미연결 항목 확인이 필요해.')
                    with lock:
                        if job['state']=='running' or ai_job['state']=='running':
                            self._json({'error':'수집·AI 분석 종료 후 확정해.'},409)
                            return
                        with connect(db_path) as con:
                            result=confirm(con,active['edition'],template_path,
                                           obj.get('confirmed_by'),obj.get('issue_number') or None,obj.get('publication_date'))
                    self._json({'ok':True,**result})
                    return
                if p == '/api/ai/review':
                    with lock:
                        if ai_job['state']=='running' or job['state']=='running':
                            self._json({'error':'수집 또는 AI 분석이 이미 진행 중입니다.'},409);return
                        with connect(db_path) as con:
                            require_draft(con,active['edition'])
                            payload=review_payload(con,active['edition'],obj.get('ids'))
                        if not payload['items']:raise ValueError('AI 분석할 언론기사가 없어.')
                        if not ai_configured():raise ValueError('OPENAI_API_KEY가 없어. JSON 내보내기·가져오기를 이용해.')
                        ai_job.clear()
                        ai_job.update(state='running',processed=0,total=len(payload['items']),
                                      edition_id=active['edition'],error=None,
                                      started_at=datetime.now(timezone.utc).isoformat(timespec='seconds'))
                        threading.Thread(target=run_ai_review,args=(payload,active['edition']),daemon=True).start()
                    self._json({'ok':True,'total':len(payload['items'])},202)
                    return
                if p == '/api/ai/ask':
                    with connect(db_path) as con:
                        result=ask(con,active['edition'],obj.get('question'),obj.get('ids'))
                    self._json(result)
                    return
                if p == '/api/edition/new':
                    start, end = obj.get('start'), obj.get('end')
                    _dates(start, end)
                    count = obj.get('target', 4)
                    if isinstance(count, bool) or not isinstance(count, int) or not 0 <= count <= 100:
                        raise ValueError('Target must be an integer 0..100')
                    title = obj.get('title') or f'{start}~{end}'
                    if not isinstance(title, str) or len(title) > 120:
                        raise ValueError('Invalid edition title')
                    with lock:
                        if job['state'] == 'running' or ai_job['state']=='running':
                            self._json({'error': 'Cannot switch edition during collection or analysis'}, 409)
                            return
                        eid = obj.get('edition_id') or f'edition-{start}-{end}'
                        if not isinstance(eid,str) or not re.fullmatch(r'[0-9A-Za-z_-]{4,72}',eid):
                            raise ValueError('회차 ID는 영문·숫자·-·_ 4~72자만 가능해.')
                        with connect(db_path) as con:
                            ensure_edition(con, eid, start, end, title, count)
                            actual=get_edition(con,eid)
                            if (actual['period_start'],actual['period_end'])!=(start,end):
                                raise ValueError('해당 회차 ID에 이미 다른 기간이 연결되어 있어.')
                            if actual['status']=='draft':
                                rules = yaml.safe_load(editorial_path.read_text(encoding='utf8'))
                                prepare(con, eid, with_groups(con,rules))
                        active['edition'] = eid
                    self._json({'ok': True, 'edition_id': eid})
                    return
                with lock, connect(db_path) as con:
                    if p == '/api/branding/default-contact':
                        self._json({'ok':True,'default_contact':save_default_contact(con,obj)})
                        return
                    if p == '/api/branding/save':
                        self._json({'ok':True,'branding':save_branding(con,obj,managed)})
                        return
                    if p == '/api/company/register':
                        rules=yaml.safe_load(editorial_path.read_text(encoding='utf8'))
                        iid=register_company(con,active['edition'],obj,with_groups(con,rules))
                        self._json({'ok':True,'item_id':iid})
                        return
                    if p == '/api/company/order':
                        set_company_order(con,active['edition'],obj.get('ids'))
                        self._json({'ok':True})
                        return
                    if p == '/api/approval/import':
                        import base64, binascii
                        ed=require_draft(con,active['edition'])
                        try:
                            raw=base64.b64decode(obj.get('content',''),validate=True)
                        except (ValueError,TypeError,binascii.Error):
                            raise ValueError('Invalid CSV file')
                        if not raw or len(raw)>2_500_000:
                            raise ValueError('CSV size must be 1..2500000 bytes')
                        if job['state']=='running' or ai_job['state']=='running':
                            raise ValueError('현재 수집 또는 분석 작업 종료 후 등록하세요.')
                        kind=obj.get('kind')
                        if not isinstance(kind,str) or kind not in APPROVAL_SPECS:
                            raise ValueError('Unknown approval category')
                        ensure_single_approval_mode(con,kind,ed,'csv')
                        saved=managed.import_file(ed['id'],'approval/'+kind,obj.get('filename') or kind,raw,'.csv')
                        result=import_approval_bytes(con,raw,kind,edition=ed)
                        rules=yaml.safe_load(editorial_path.read_text(encoding='utf8'))
                        prepare(con,ed['id'],with_groups(con,rules))
                        self._json({'ok':True,**result,'managed_file':saved})
                        return
                    if p == '/api/edition/publication':
                        require_draft(con,active['edition'])
                        number=obj.get('issue_number') or None
                        published=obj.get('publication_date') or None
                        if number is not None:
                            number=normalize_issue_number(number)
                        if number and issue_number_in_use(con,number,active['edition']):
                            raise ValueError('Issue number already in use')
                        if published is not None:
                            if not isinstance(published,str) or date.fromisoformat(published).isoformat()!=published:
                                raise ValueError('Invalid publication date')
                        con.execute('UPDATE editions SET issue_number=?,publication_date=? WHERE id=?',(number,published,active['edition']))
                        con.commit()
                        self._json({'ok':True})
                        return
                    if p == '/api/settings/sources/save':
                        key,url=obj.get('key'),obj.get('url')
                        if key not in configured or not isinstance(url,str):
                            raise ValueError('Unknown source')
                        parsed=urlsplit(url.strip())
                        if parsed.scheme not in ('http','https') or not parsed.hostname or parsed.username or parsed.password:
                            raise ValueError('주소는 http:// 또는 https:// 로 시작하는 올바른 URL이어야 합니다.')
                        url=url.strip()
                        text=sources_path.read_text(encoding='utf8')
                        pattern=re.compile(r'(key:\s*"'+re.escape(key)+r'"[^}]*?url:\s*")[^"]*(")')
                        text2,count=pattern.subn(lambda m:m.group(1)+url+m.group(2),text,count=1)
                        if count!=1:
                            raise ValueError('config/sources.yaml에서 해당 수집원을 찾지 못했습니다.')
                        sources_path.write_text(text2,encoding='utf8')
                        configured[key]['url']=url
                        self._json({'ok':True,'key':key,'url':url,
                                    'sources':[{'key':v['key'],'group':v['group'],'url':v['url'],'label':v.get('label',''),'pagination':v.get('pagination',''),'parse':v.get('parse','')} for v in configured.values()]})
                        return
                    if p in ('/api/settings/sources/add','/api/settings/sources/delete'):
                        text=sources_path.read_text(encoding='utf8')
                        if p.endswith('/add'):
                            name,url,group=obj.get('name'),obj.get('url'),obj.get('group')
                            if group not in ('mfds','industry') or not isinstance(name,str) or not name.strip() or len(name.strip())>60 or not isinstance(url,str):
                                raise ValueError('수집원 이름과 구분, 주소를 확인해 주세요.')
                            name,url=name.strip(),url.strip()
                            parsed=urlsplit(url)
                            if parsed.scheme not in ('http','https') or not parsed.hostname or parsed.username or parsed.password or '"' in url or '"' in name:
                                raise ValueError('주소는 http:// 또는 https:// 로 시작하는 올바른 URL이어야 합니다.')
                            if any(v['url']==url for v in configured.values()):
                                raise ValueError('이미 등록된 주소입니다.')
                            base='custom_'+re.sub(r'[^a-z0-9]+','_',parsed.hostname.lower()).strip('_')
                            key=base;seq=2
                            while key in configured:key=f'{base}_{seq}';seq+=1
                            extra=', html_section: "mfds.notices"' if group=='mfds' else ', rights_check_required: true'
                            line=f'      - {{key: "{key}", label: "{name}", url: "{url}"{extra}}}\n'
                            marker='  industry:\n' if group=='mfds' else '    html_sections:'
                            if marker not in text:raise ValueError('config/sources.yaml 구조를 확인해 주세요.')
                            text=text.replace(marker,line+marker,1)
                            spec={'key':key,'label':name,'url':url,'group':group,'pagination':'server_period_page' if group=='mfds' else 'page_param','parse':'mfds_board_link_or_onclick' if group=='mfds' else 'generic_article_link',
                                  'method':'mfds_board' if group=='mfds' else 'public_list',
                                  'html_section':'mfds.notices' if group=='mfds' else 'industry.unclassified'}
                            if group=='industry':spec['rights_check_required']=True
                            sources_path.write_text(text,encoding='utf8');configured[key]=spec
                        else:
                            key=obj.get('key')
                            if key not in configured:raise ValueError('삭제할 수집원을 찾지 못했습니다.')
                            pattern=re.compile(r'^[^\n]*key:\s*"'+re.escape(key)+r'"[^\n]*\n',re.M)
                            text2,count=pattern.subn('',text,count=1)
                            if count!=1:raise ValueError('config/sources.yaml에서 해당 수집원을 찾지 못했습니다.')
                            sources_path.write_text(text2,encoding='utf8');configured.pop(key)
                        self._json({'ok':True,'sources':[{'key':v['key'],'group':v['group'],'url':v['url'],'label':v.get('label',''),'pagination':v.get('pagination',''),'parse':v.get('parse','')} for v in configured.values()]})
                        return
                    if p == '/api/settings/directsend/save':
                        self._json({'ok':True,'directsend':_save_directsend_settings(workspace,obj)})
                        return
                    if p == '/api/review-groups/save':
                        group_id=save_group(con,obj)
                        self._json({'ok':True,'id':group_id,'groups':list_groups(con)})
                        return
                    if p == '/api/review-groups/delete':
                        delete_group(con,obj.get('id'))
                        self._json({'ok':True,'groups':list_groups(con)})
                        return
                    if p == '/api/review-groups/recalculate':
                        require_draft(con,active['edition'])
                        rules=yaml.safe_load(editorial_path.read_text(encoding='utf8'))
                        current_undated=[r['id'] for r in edition_rows(con,active['edition']) if not r['published_at']]
                        count=prepare(con,active['edition'],with_groups(con,rules),extra_ids=current_undated)
                        self._json({'ok':True,'candidates':count})
                        return
                    if p == '/api/industry/bulk':
                        result=bulk_industry(con,active['edition'],obj.get('mode'),obj.get('ids'),obj.get('value'))
                        self._json({'ok':True,**result})
                        return
                    if p == '/api/ai/import':
                        import base64,binascii
                        eid=active['edition']
                        require_draft(con,eid)
                        if 'content' in obj:
                            try:raw=base64.b64decode(obj['content'],validate=True)
                            except (ValueError,TypeError,binascii.Error):raise ValueError('Invalid JSON file')
                            if not raw or len(raw)>1_000_000:raise ValueError('JSON size must be 1..1000000 bytes')
                            payload=json.loads(raw.decode('utf-8-sig'))
                        else:
                            payload=obj
                            raw=json.dumps(obj,ensure_ascii=False,indent=2).encode('utf8')
                        if not isinstance(payload,dict) or not isinstance(payload.get('items'),list):
                            raise ValueError('items array required')
                        saved=managed.import_file(eid,'ai',obj.get('filename') or 'ai_result',raw,'.json')
                        touched=import_ai(con,eid,payload)
                        self._json({'ok':True,'analysed':touched,'managed_file':saved})
                        return
                    if p == '/api/decision':
                        update_decision(con, active['edition'], obj['item_id'], obj['changes'])
                    elif p == '/api/top-order':
                        set_top_order(con, active['edition'], obj['ids'])
                    elif p == '/api/target':
                        require_draft(con,active['edition'])
                        num = obj['count']
                        if isinstance(num, bool) or not isinstance(num, int) or not 0 <= num <= 100:
                            raise ValueError('Target must be an integer 0..100')
                        con.execute('UPDATE editions SET top_target=? WHERE id=?', (num, active['edition']))
                        con.commit()
                    else:
                        self._json({'error': 'Unknown endpoint'}, 404)
                        return
                self._json({'ok': True})
            except OSError:
                self._json({'error':'관리 파일 저장 또는 읽기 실패 · 폴더 권한 및 여유 공간을 확인하세요.'},500)
            except (ValueError, KeyError, TypeError, json.JSONDecodeError) as exc:
                self._json({'error': str(exc)}, 400)

        def log_message(self, *args):
            pass

    server = ThreadingHTTPServer(('127.0.0.1', int(port)), Handler)
    print(f'편집 화면: http://127.0.0.1:{port}/  (Ctrl+C 종료)')
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()

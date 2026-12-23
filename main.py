"""MEDiTIP standalone collection/editor MVP — runs locally without any AI API.
Examples:
  python main.py init
  python main.py seed-demo
  python main.py serve
  python main.py collect --source press --method rss --start 2026-11-16 --end 2026-11-22
"""

import argparse
import json
import sys
from pathlib import Path

import yaml

from meditip.collect.adapters.approval_records import import_approval_csv
from meditip.collect.source_profiles import source_specs
from meditip.collect.collection_service import collect_source, import_snapshot
from meditip.core.app_config import load_project_env
from meditip.core.db import connect, ensure_edition, get_edition, setup
from meditip.core.edition_state import require_draft
from meditip.core.managed_files import ManagedFiles, workspace_for_db
from meditip.core.messages import MessageError, exception_payload, message
from meditip.core.server import serve
from meditip.edit.edition_confirmation import confirm, confirmed_html, week_label
from meditip.preview.rendering import render
from meditip.review.ai_review import analyze, review_payload
from meditip.review.editorial_review import import_ai, prepare

ROOT=Path(__file__).resolve().parent
DEFAULT_DB=ROOT/'data'/'newsletter.db'

def read_config():return yaml.safe_load((ROOT/'config'/'sources.yaml').read_text(encoding='utf8'))

def read_editorial():return yaml.safe_load((ROOT/'config'/'editorial.yaml').read_text(encoding='utf8'))

def main():
    load_project_env(ROOT)
    p=argparse.ArgumentParser(description='MEDiTIP standalone newsletter MVP (never sends email)')
    p.add_argument('--db',default=str(DEFAULT_DB),help='SQLite path')
    sub=p.add_subparsers(dest='command',required=True)
    sub.add_parser('init',help='Create local SQLite database')
    sub.add_parser('seed-demo',help='Import the provided 7-item historical fixture (not a live crawl)')
    edt=sub.add_parser('edition',help='Create a weekly/quarterly/custom edition')
    edt.add_argument('id');edt.add_argument('--start',required=True);edt.add_argument('--end',required=True);edt.add_argument('--title');edt.add_argument('--target',type=int,default=4)
    prep=sub.add_parser('prepare',help='Apply deterministic first-pass ranking and populate editor')
    prep.add_argument('id')
    collector=sub.add_parser('collect',help='Attempt permitted public RSS / list metadata crawl')
    collector.add_argument('--source',required=True,help='One source key in config/sources.yaml')
    collector.add_argument('--method',choices=['rss','board'],default='board')
    collector.add_argument('--start',required=True);collector.add_argument('--end',required=True)
    collector.add_argument('--max-pages',type=int,default=2)
    imp=sub.add_parser('import-json',help='Import JSON object with records[]; imported evidence not reverified')
    imp.add_argument('path');imp.add_argument('--source',default='provided_json')
    appr=sub.add_parser('import-approval-csv',help='Import manually exported approval CSV without claiming official API coverage')
    appr.add_argument('path');appr.add_argument('--kind',choices=['clinical','treatment','drug'],default='clinical')
    exp=sub.add_parser('export-html',help='Render actual 892-derived email template to a local file')
    exp.add_argument('id');exp.add_argument('--out')
    export_ai=sub.add_parser('export-ai',help='Export candidate items for external GPT analysis')
    export_ai.add_argument('id');export_ai.add_argument('--out')
    ai=sub.add_parser('import-ai',help='Import AI proposals; preserve human decisions')
    ai.add_argument('id');ai.add_argument('path')
    ai_run=sub.add_parser('ai-review',help='Explicit AI API review; suggestions only, not auto-applied')
    ai_run.add_argument('id');ai_run.add_argument('--out');ai_run.add_argument('--model')
    issue_status=sub.add_parser('issue-status',help='Show issue, week, confirmation state')
    issue_status.add_argument('id')
    confirmation=sub.add_parser('confirm',help='Freeze final HTML and the source/decision snapshot')
    confirmation.add_argument('id');confirmation.add_argument('--by',required=True)
    confirmation.add_argument('--number');confirmation.add_argument('--acknowledge',action='store_true')
    app=sub.add_parser('serve',help='Launch local-only editorial UI')
    app.add_argument('--edition',default='demo-2026-11-16-22');app.add_argument('--port',type=int,default=8765)
    args=p.parse_args()
    if args.command=='serve':
        with connect(args.db) as con:setup(con);get_edition(con,args.edition)
        return serve(args.db,ROOT/'meditip'/'preview'/'templates'/'892_slots_original.html',ROOT/'meditip'/'ui'/'editor.html',args.edition,args.port)
    with connect(args.db) as con:
        setup(con)
        if args.command=='init':print(message('CLI_DB_READY', path=args.db))
        elif args.command=='seed-demo':
            fixture=json.loads((ROOT/'fixtures'/'mfds_2026-11-16_22_partial.json').read_text(encoding='utf8'))
            n=import_snapshot(con,fixture,'mfds_sample_2026w47')
            id='demo-2026-11-16-22'
            ensure_edition(con,id,'2026-11-16','2026-11-22','2026-11-16~22 2차 테스트 재현',4)
            m=prepare(con,id,read_editorial())
            print(message('CLI_DEMO_IMPORTED', count=n, items=m))
            print(message('CLI_START_HINT'))
        elif args.command=='edition':
            if args.start>args.end:raise MessageError('DATE_ORDER_INVALID')
            if not 0<=args.target<=100:raise MessageError('TOP_TARGET_INVALID')
            ensure_edition(con,args.id,args.start,args.end,args.title,args.target)
            print(message('CLI_EDITION_READY', edition=args.id))
        elif args.command=='prepare':print(message('CLI_PREPARED', edition=args.id, count=prepare(con,args.id,read_editorial())))
        elif args.command=='collect':
            if args.start>args.end:raise MessageError('DATE_RANGE_INVALID')
            sources={s['key']:s for s in source_specs(read_config())}
            if args.source not in sources:raise MessageError('SOURCE_UNKNOWN', diagnostic='Unknown source key (see config/sources.yaml): '+args.source)
            spec=sources[args.source]
            if spec['group']=='industry' and args.method=='rss':raise MessageError('MEDIA_RSS_UNVERIFIED')
            # Actual website conditions must be checked by the operator before live media crawling.
            print(json.dumps(collect_source(con,spec,args.start,args.end,args.method,args.max_pages),ensure_ascii=False,indent=2))
        elif args.command=='import-json':
            path=Path(args.path);raw=path.read_bytes();payload=json.loads(raw.decode('utf-8-sig'))
            ManagedFiles(workspace_for_db(args.db)).save('imports/unassigned/json',path.name,raw,'.json')
            print(message('CLI_SNAPSHOT_IMPORTED', count=import_snapshot(con,payload,args.source)))
        elif args.command=='import-approval-csv':
            path=Path(args.path)
            ManagedFiles(workspace_for_db(args.db)).save('imports/unassigned/approval/'+args.kind,path.name,path.read_bytes(),'.csv')
            print(json.dumps(import_approval_csv(con,args.path,args.kind),ensure_ascii=False,indent=2))
        elif args.command=='export-html':
            html=confirmed_html(con,args.id) or render(con,args.id,ROOT/'meditip'/'preview'/'templates'/'892_slots_original.html')
            if not args.out:
                managed=ManagedFiles(workspace_for_db(args.db))
                saved=managed.export_file(args.id,'confirmed' if confirmed_html(con,args.id) is not None else 'draft','newsletter',html,'.html')
                print(message('CLI_HTML_SAVED', path=managed.root/saved));return
            out=Path(args.out)
            out.parent.mkdir(parents=True,exist_ok=True)
            out.write_text(html,encoding='utf8')
            print(message('CLI_DRAFT_SAVED', path=out, size=len(html.encode('utf8'))))
        elif args.command=='export-ai':
            payload=review_payload(con,args.id)
            if not args.out:
                managed=ManagedFiles(workspace_for_db(args.db))
                saved=managed.export_file(args.id,'ai','candidates',json.dumps(payload,ensure_ascii=False,indent=2),'.json')
                print(message('CLI_AI_INPUT_SAVED', path=managed.root/saved));return
            out=Path(args.out)
            out.parent.mkdir(parents=True,exist_ok=True)
            out.write_text(json.dumps(payload,ensure_ascii=False,indent=2),encoding='utf8');print(message('CLI_AI_INPUT_SAVED', path=out))
        elif args.command=='import-ai':
            require_draft(con,args.id)
            path=Path(args.path);raw=path.read_bytes();payload=json.loads(raw.decode('utf-8-sig'))
            ManagedFiles(workspace_for_db(args.db)).import_file(args.id,'ai',path.name,raw,'.json')
            print(message('CLI_AI_IMPORTED', count=import_ai(con,args.id,payload)))
        elif args.command=='issue-status':
            e=get_edition(con,args.id)
            print(json.dumps({'id':args.id,'status':e['status'],'week':week_label(e['period_start'],e['period_end']),
                   'period_start':e['period_start'],'period_end':e['period_end'],
                   'issue_number':e['issue_number'],'confirmed_at':e['confirmed_at']},ensure_ascii=False,indent=2))
        elif args.command=='confirm':
            if not args.acknowledge:raise MessageError('CONFIRM_ACK_REQUIRED')
            print(json.dumps(confirm(con,args.id,ROOT/'meditip'/'preview'/'templates'/'892_slots_original.html',
                                     args.by,args.number),ensure_ascii=False,indent=2))
        elif args.command=='ai-review':
            payload=review_payload(con,args.id)
            require_draft(con,args.id)
            proposed=analyze(payload,args.model)
            if args.out:
                Path(args.out).write_text(json.dumps(proposed,ensure_ascii=False,indent=2),encoding='utf8')
                print(message('CLI_AI_PROPOSALS_SAVED', path=args.out))
            else:
                print(message('CLI_AI_SUGGESTIONS_ADDED', count=import_ai(con,args.id,proposed)))

if __name__=='__main__':
    try:main()
    except Exception as exc:
        failure = exception_payload(exc, context='cli', fallback='CLI_FAILED')
        print(failure['error'], '['+failure['error_code']+']', file=sys.stderr)
        sys.exit(1)

"""User-managed recommendation keyword groups; newsletter output sections remain fixed."""
import json
from uuid import uuid4
from meditip.core.messages import GROUP_INPUT_INVALID, GROUP_NAME_LENGTH, GROUP_SECTION_CHOICE, GROUP_KEYWORD_COUNT, GROUP_KEYWORD_INVALID, GROUP_RECOMMEND_REQUIRED, GROUP_NOT_FOUND, GROUP_NAME_DUPLICATED, GROUP_ID_INVALID, GROUP_DELETE_NOT_FOUND

SECTIONS = ('industry.policy', 'industry.market', 'industry.global', 'industry.rnd')
LABELS = {'industry.policy':'정책', 'industry.market':'시장',
          'industry.global':'글로벌', 'industry.rnd':'연구개발'}


def init_groups(con, defaults):
    con.executescript('''
    CREATE TABLE IF NOT EXISTS review_groups (
      id TEXT PRIMARY KEY, label TEXT NOT NULL UNIQUE, target_section TEXT NOT NULL,
      keywords_json TEXT NOT NULL, recommend INTEGER NOT NULL DEFAULT 1,
      created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
    );
    CREATE TABLE IF NOT EXISTS config_meta (key TEXT PRIMARY KEY, value TEXT NOT NULL);
    ''')
    if not con.execute("SELECT 1 FROM config_meta WHERE key='review_groups_seeded'").fetchone():
        for section in SECTIONS:
            terms=(defaults or {}).get(section,[])
            con.execute('''INSERT OR IGNORE INTO review_groups(id,label,target_section,keywords_json,recommend)
                           VALUES(?,?,?,?,1)''',
                        ('default-'+section.split('.')[-1],LABELS[section],section,
                         json.dumps(list(terms),ensure_ascii=False)))
        con.execute("INSERT INTO config_meta VALUES('review_groups_seeded','1')")
        con.commit()


def list_groups(con):
    return [{'id':r['id'],'label':r['label'],'target_section':r['target_section'],
             'keywords':json.loads(r['keywords_json']),'recommend':bool(r['recommend'])}
            for r in con.execute('SELECT * FROM review_groups ORDER BY created_at,id')]


def save_group(con, data):
    if not isinstance(data,dict):raise ValueError(GROUP_INPUT_INVALID)
    label=data.get('label');section=data.get('target_section');keywords=data.get('keywords');recommend=data.get('recommend')
    if not isinstance(label,str) or not 1<=len(label.strip())<=40:raise ValueError(GROUP_NAME_LENGTH)
    label=label.strip()
    if section not in SECTIONS:raise ValueError(GROUP_SECTION_CHOICE)
    if not isinstance(keywords,list) or not 1<=len(keywords)<=30 or not all(isinstance(k,str) for k in keywords):
        raise ValueError(GROUP_KEYWORD_COUNT)
    norm=list(dict.fromkeys(k.strip() for k in keywords if k.strip()))
    if not norm or any(len(k)>60 for k in norm):raise ValueError(GROUP_KEYWORD_INVALID)
    if not isinstance(recommend,bool):raise ValueError(GROUP_RECOMMEND_REQUIRED)
    group_id=data.get('id')
    if group_id is not None and (not isinstance(group_id,str) or not con.execute('SELECT 1 FROM review_groups WHERE id=?',(group_id,)).fetchone()):
        raise ValueError(GROUP_NOT_FOUND)
    if con.execute('SELECT 1 FROM review_groups WHERE label=? AND id<>?',(label,group_id or '')).fetchone():
        raise ValueError(GROUP_NAME_DUPLICATED)
    group_id=group_id or 'custom-'+uuid4().hex[:16]
    con.execute('''INSERT INTO review_groups(id,label,target_section,keywords_json,recommend)
                   VALUES(?,?,?,?,?) ON CONFLICT(id) DO UPDATE SET label=excluded.label,
                   target_section=excluded.target_section,keywords_json=excluded.keywords_json,
                   recommend=excluded.recommend''',
                (group_id,label,section,json.dumps(norm,ensure_ascii=False),int(recommend)))
    con.commit()
    return group_id


def delete_group(con,group_id):
    if not isinstance(group_id,str):raise ValueError(GROUP_ID_INVALID)
    deleted=con.execute('DELETE FROM review_groups WHERE id=?',(group_id,)).rowcount
    if deleted!=1:raise ValueError(GROUP_DELETE_NOT_FOUND)
    con.commit()


def with_groups(con,editorial):
    return {**(editorial or {}),'review_groups':list_groups(con)}

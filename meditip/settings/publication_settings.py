"""환경설정: 브랜드·연락처와 다이렉트센드 설정."""

import base64
import binascii
import json
import os
import re
import tempfile
from pathlib import Path
from urllib.parse import urlsplit

from dotenv import dotenv_values

from meditip.core.messages import MessageError

FIELDS={'contact_name':80,'phone':80,'email':254,'address':300,'website':500}
IMAGES=('logo','banner','footer')
# Original user-provided issue 892 (2026-11-17), sample defaults, not independently current.
SAMPLE_CONTACT={'contact_name':'최서영','phone':'070-7733-0340','email':'sychoi@meditip.co.kr',
                'address':'서울특별시 강남구 개포로 619, 10층 (개포동, 서울강남우체국빌딩) 우.06336',
                'website':'http://meditip.co.kr/'}

def get_default_contact(con):
    row=con.execute("SELECT value FROM newsletter_branding WHERE key='default_contact'").fetchone()
    return json.loads(row['value']) if row else dict(SAMPLE_CONTACT)

def validated_contact(obj):
    data={}
    for key,limit in FIELDS.items():
        value=obj.get(key,'')
        if not isinstance(value,str) or len(value)>limit or any(ord(c)<32 for c in value):
            raise MessageError('BRANDING_FIELD_INVALID', diagnostic='Invalid branding field: '+key)
        data[key]=value.strip()
    if data['email'] and not re.fullmatch(r'[^\s@]+@[^\s@]+\.[^\s@]+',data['email']):
        raise MessageError('CONTACT_EMAIL_INVALID')
    if data['website']:
        url=urlsplit(data['website'])
        if url.scheme not in ('https','http') or not url.hostname or url.username or url.password:
            raise MessageError('WEBSITE_URL_INVALID')
    return data

def save_default_contact(con,obj):
    data=validated_contact(obj)
    # Keep the current effective publishing contact even before its first explicit save.
    current=get_branding(con)
    con.execute("INSERT OR IGNORE INTO newsletter_branding VALUES('branding',?)",(json.dumps(current,ensure_ascii=False),))
    con.execute("INSERT INTO newsletter_branding VALUES('default_contact',?) ON CONFLICT(key) DO UPDATE SET value=excluded.value",
                (json.dumps(data,ensure_ascii=False),))
    con.commit()
    return data

def get_branding(con):
    row=con.execute("SELECT value FROM newsletter_branding WHERE key='branding'").fetchone()
    return json.loads(row['value']) if row else get_default_contact(con)

def public_branding(con):
    data=get_branding(con)
    return {**{key:data.get(key,'') for key in FIELDS},
            **{key+'_custom':bool(data.get(key)) for key in IMAGES},'sample_contact':dict(SAMPLE_CONTACT),'default_contact':get_default_contact(con)}

def save_branding(con,obj,managed=None):
    data=get_branding(con)
    data.update(validated_contact(obj))
    for key in IMAGES:
        image=obj.get(key)
        if image is None:continue
        if image=='':data.pop(key,None);continue
        if not isinstance(image,str) or not image.startswith(('data:image/jpeg;base64,','data:image/png;base64,')):
            raise MessageError('IMAGE_FORMAT_INVALID')
        mime,encoded=image.split(',',1)
        try:raw=base64.b64decode(encoded,validate=True)
        except (ValueError,binascii.Error):raise MessageError('IMAGE_DATA_INVALID')
        if not raw or len(raw)>1_000_000:raise MessageError('IMAGE_SIZE_INVALID')
        if mime=='data:image/jpeg;base64':
            if not raw.startswith(b'\xff\xd8\xff') or not raw.endswith(b'\xff\xd9'):raise MessageError('JPEG_INVALID')
        elif not raw.startswith(b'\x89PNG\r\n\x1a\n') or raw[12:16]!=b'IHDR':
            raise MessageError('PNG_INVALID')
        data[key]=image
    if managed:
        for key in IMAGES:
            if data.get(key):managed.brand_image(key,data[key])
    con.execute("INSERT INTO newsletter_branding VALUES('branding',?) ON CONFLICT(key) DO UPDATE SET value=excluded.value",
                (json.dumps(data,ensure_ascii=False),))
    con.commit()
    return public_branding(con)

def default_banner(template_path):
    return bundled_image(template_path,'meditip-banner-hd.jpg') or bundled_image(template_path,'meditip-mvp-banner.jpg')

def default_footer(template_path):
    return bundled_image(template_path,'meditip-footer-hd.jpg')

def bundled_image(template_path,name):
    base=Path(template_path).resolve().parent.parent.parent/'ui'/'assets'/'newsletter'
    path=base/name
    if path.is_file():
        return 'data:image/jpeg;base64,'+base64.b64encode(path.read_bytes()).decode('ascii')
    svg=base/(name+'.svg')
    if svg.is_file():
        import re as _re
        m=_re.search(r'base64,([A-Za-z0-9+/=]+)',svg.read_text(encoding='utf8'))
        if m:return 'data:image/jpeg;base64,'+m.group(1)
    return ''

def contact_lines(data):
    result=[]
    if data.get('address'):result.append(data['address'])
    line=' · '.join(data[k] for k in ('contact_name','phone','email') if data.get(k))
    if line:result.append(line)
    if data.get('website'):result.append(data['website'])
    return result


DIRECTSEND_ENV_KEYS = ('DIRECTSEND_ENABLED', 'DIRECTSEND_USERNAME', 'DIRECTSEND_API_KEY', 'DIRECTSEND_SENDER', 'DIRECTSEND_SENDER_NAME')

def _directsend_values(workspace):
    values = {key: os.environ.get(key, '') for key in DIRECTSEND_ENV_KEYS}
    env_path = Path(workspace) / '.env'
    if env_path.is_file():
        stored = dotenv_values(env_path, encoding="utf8", interpolate=False)
        for key in values:
            if not values[key]:
                values[key] = stored.get(key) or ""
    return values

def _directsend_settings(workspace):
    values = _directsend_values(workspace)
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
            raise MessageError('DIRECTSEND_SETTINGS_INVALID')
        updates['DIRECTSEND_ENABLED'] = '1' if obj['enabled'] else '0'
    for field, env_key in fields.items():
        value = obj.get(field)
        if value is None:
            continue
        if not isinstance(value, str) or len(value) > 500 or '\n' in value or '\r' in value:
            raise MessageError('DIRECTSEND_SETTINGS_INVALID')
        value = value.strip()
        if field == 'sender_name' and len(value) > 35:
            raise MessageError('MAIL_SENDER_NAME_LIMIT')
        if field == 'api_key' and not value:
            continue  # 빈 입력은 기존 키 유지
        updates[env_key] = value
    if updates.get('DIRECTSEND_SENDER') and not re.fullmatch(r'[^@\s]+@[^@\s]+\.[^@\s]+', updates['DIRECTSEND_SENDER']):
        raise MessageError('SENDER_EMAIL_INVALID')
    env_path = Path(workspace) / '.env'
    lines = env_path.read_text(encoding='utf8').splitlines() if env_path.is_file() else []
    seen = set()
    out = []
    for line in lines:
        key = line.split('=', 1)[0].strip() if '=' in line else ''
        if key in updates:
            if key not in seen:
                out.append(key + '=' + json.dumps(updates[key], ensure_ascii=False))
                seen.add(key)
        else:
            out.append(line)
    for key, value in updates.items():
        if key not in seen:
            out.append(key + '=' + json.dumps(value, ensure_ascii=False))
    # Avoid replacing the prior settings with a partially written file.
    temp_path = None
    try:
        with tempfile.NamedTemporaryFile(mode="w", encoding="utf8", dir=env_path.parent, delete=False) as handle:
            temp_path = Path(handle.name)
            handle.write('\n'.join(out) + '\n')
        os.replace(temp_path, env_path)
    finally:
        if temp_path is not None and temp_path.exists():
            temp_path.unlink()
    for key, value in updates.items():
        os.environ[key] = value
    return _directsend_settings(workspace)

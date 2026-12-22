"""Source URL/parse/pagination definitions stay explicit and consistent."""
from pathlib import Path
from urllib.parse import urlparse

import yaml

from meditip.collect.source_profiles import SOURCE_PROFILES, source_profile, source_specs

ROOT = Path(__file__).resolve().parents[1]
CONFIG = yaml.safe_load((ROOT / 'config' / 'sources.yaml').read_text(encoding='utf8'))


def test_every_configured_source_has_label_parse_pagination():
    specs = list(source_specs(CONFIG))
    assert len(specs) == 13
    for spec in specs:
        assert spec['label']
        assert spec['parse'] in {
            'mfds_board_link_or_onclick', 'generic_article_link', 'medicaltimes_card'}
        assert spec['pagination'] in {
            'server_period_page', 'page_param', 'load_more_page', 'offset_num_start'}
        # config and code profile table agree
        assert SOURCE_PROFILES[spec['key']] == (
            spec['label'], spec['parse'], spec['pagination'])


def test_start_urls_are_list_addresses_not_homepages():
    for spec in source_specs(CONFIG):
        path = urlparse(spec['url']).path
        assert path not in ('', '/'), spec['key']
    by_key = {s['key']: s for s in source_specs(CONFIG)}
    assert by_key['medisobizanews']['url'].endswith('articleList.html?page=1&sc_order_by=E')
    assert by_key['kpanews']['pagination'] == 'load_more_page'
    assert by_key['yakup']['pagination'] == 'offset_num_start'
    assert by_key['medicaltimes']['parse'] == 'medicaltimes_card'
    # 환경설정 필드에 보이는 주소가 실제 수집 시작 주소와 같아야 한다.
    assert by_key['medicaltimes']['url'] == (
        'https://www.medicaltimes.com/Main/News/List.html?page=0&MainCate=&SubCate='
        '&News_Level=&SectionTop=&ReporterID=&TargetDate=&keyword=')
    from meditip.core.ui_assets import read_editor_script
    editor_js = read_editor_script(ROOT / 'meditip' / 'ui' / 'assets')
    assert "더보기 data-page" in editor_js
    assert '더보기 → page 증가' not in editor_js
    assert all(s['pagination'] == 'server_period_page'
               for s in source_specs(CONFIG) if s['group'] == 'mfds')


def test_custom_source_gets_group_default_profile():
    industry = source_profile({'key': 'custom_x', 'label': '새 언론', 'group': 'industry'})
    assert {k:industry[k] for k in ('label','parse','pagination','date_strategy')} == {'label':'새 언론','parse':'generic_article_link','pagination':'page_param','date_strategy':'structured_or_context'}
    mfds = source_profile({'key': 'custom_y', 'label': '새 게시판', 'group': 'mfds'})
    assert mfds['pagination'] == 'server_period_page'
    assert mfds['parse'] == 'mfds_board_link_or_onclick'


def test_explicit_config_url_is_not_replaced_by_old_hardcoded_fallback():
    from copy import deepcopy
    cfg=deepcopy(CONFIG)
    for media in cfg["sources"]["industry"]["media"]:
        if media["key"]=="medisobizanews":
            media["url"]="https://www.medisobizanews.com/"
        if media["key"]=="kpanews":
            media["url"]="https://www.kpanews.co.kr/"
    actual={spec["key"]:spec["url"] for spec in source_specs(cfg)}
    assert actual["medisobizanews"]=="https://www.medisobizanews.com/"
    assert actual["kpanews"]=="https://www.kpanews.co.kr/"

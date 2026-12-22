from meditip.core.metadata_quality import strip_rank_prefix
from meditip.collect.strategies.article_list import parse_public_list
from meditip.preview.content_blocks import effective


def test_rank_number_mixed_into_headline_is_removed():
    assert strip_rank_prefix('1 [일본성형외과학회] 로킷헬스케어 재생패치 쓴 일본 교수') == '[일본성형외과학회] 로킷헬스케어 재생패치 쓴 일본 교수'
    assert strip_rank_prefix('10 자큐보 확보한 제일약품, 당뇨병 치료제 4품목 시장 철수') == '자큐보 확보한 제일약품, 당뇨병 치료제 4품목 시장 철수'
    assert strip_rank_prefix('4 [2026년 결산] 혁신형 제약기업 기준 상향') == '[2026년 결산] 혁신형 제약기업 기준 상향'


def test_genuine_number_titles_are_kept():
    assert strip_rank_prefix('2026년 결산 혁신형 제약기업 기준 상향') == '2026년 결산 혁신형 제약기업 기준 상향'
    assert strip_rank_prefix('3 개월 만에 매출 두 배로 늘어난 제약사') == '3 개월 만에 매출 두 배로 늘어난 제약사'
    assert strip_rank_prefix('5 가지 방법으로 보는 약가 정책 변화') == '5 가지 방법으로 보는 약가 정책 변화'


def test_public_list_rank_anchor_title_is_cleaned():
    html = '<ul><li><a href="https://www.yakup.com/news/index.html?mode=view&nid=12345"><span>2</span> [제약보안 리부트] 뚫리면 신약·공장 멈춘다</a><span>2026-12-22</span></li></ul>'
    rows = parse_public_list(html, 'https://www.yakup.com/news/index.html', 'yakup', 'industry', 'industry.unclassified')
    assert rows and rows[0]['title'] == '[제약보안 리부트] 뚫리면 신약·공장 멈춘다'


def test_stored_title_display_is_cleaned_but_override_kept():
    assert effective({'title': '5 제약바이오 IPO 공모액 반토막', 'title_override': None}, 'title') == '제약바이오 IPO 공모액 반토막'
    assert effective({'title': '5 제약바이오 IPO 공모액 반토막', 'title_override': '5 제약바이오 IPO'}, 'title') == '5 제약바이오 IPO'

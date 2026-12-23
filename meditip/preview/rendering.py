"""미리보기·확정 출력: 뉴스레터 HTML 렌더링."""

from html import escape
from pathlib import Path
from urllib.parse import urlsplit

from bs4 import BeautifulSoup

from meditip.collect.source_links import approval_search_url
from meditip.core.db import edition_rows, get_edition
from meditip.core.messages import MessageError
from meditip.edit.decisions import company_output_rows
from meditip.preview.content_blocks import (
    approval_table,
    company_cards,
    dedupe_sections,
    group_html,
    mfds_unique_sectioned,
    top_output_rows,
    top_table,
    txt,
)
from meditip.preview.mail_templates import render_outlook_cards, validate_template_id
from meditip.settings.publication_settings import (
    contact_lines,
    default_banner,
    default_footer,
    get_branding,
)


def render(
    con, edition_id, template_path, final=False, preview=False, template_id=None
):
    edition = get_edition(con, edition_id)
    selected = validate_template_id(
        template_id or edition.get("template_id") or "classic"
    )
    if selected == "outlook_cards":
        return render_outlook_cards(con, edition_id, final=final, preview=preview)
    rows = edition_rows(con, edition_id)
    publish_view = final or preview
    if publish_view:
        # AI summaries are proposals until saved explicitly by a human.
        for row in rows:
            if row.get("summary_override") is None:
                row["ai_summary"] = None
    tops, company = dedupe_sections(
        top_output_rows(rows, edition["top_target"]), company_output_rows(rows)
    )
    shown = tops + company
    soup = BeautifulSoup(Path(template_path).read_text(encoding="utf-8"), "html.parser")
    branding = get_branding(con)
    for slot, src, width in (
        ("logo", branding.get("logo", ""), 320),
        ("banner", branding.get("banner") or default_banner(template_path), 800),
        ("footer", branding.get("footer") or default_footer(template_path), 800),
    ):
        node = soup.select_one('[data-image-slot="' + slot + '"]')
        if node is not None and src:
            img = soup.new_tag(
                "img",
                src=src,
                alt="MEDiTIP 뉴스레터 "
                + (
                    "MVP 이미지"
                    if slot == "banner" and not branding.get("banner")
                    else slot
                ),
                width=str(width),
            )
            img["style"] = (
                "display:block;width:100%;max-width:"
                + str(width)
                + "px;height:auto;border:0"
            )
            node.clear()
            node.append(img)
    if (
        not branding.get("logo")
        and not branding.get("banner")
        and default_banner(template_path)
    ):
        logo = soup.select_one('[data-image-slot="logo"]')
        if logo:
            logo.clear()
    contact = soup.select_one("[data-contact-slot]")
    if contact:
        contact.clear()
        heading = soup.new_tag("strong")
        heading["style"] = "font-size:14px;color:#153b62"
        heading.string = "MEDiTIP 뉴스레터 · 의약품 시장 정보 제공"
        contact.append(heading)
        for line in contact_lines(branding):
            contact.append(soup.new_tag("br"))
            # Preserve normal text when an address/contact is changed; never bake it into an image.
            contact.append(line)
    first = soup.select_one("#i8voq4")
    second = soup.select_one("#icsna")
    if not first or not second:
        raise MessageError('TEMPLATE_TOP_MISSING')
    if tops:
        first.replace_with(BeautifulSoup(top_table(tops), "html.parser"))
    else:
        # 주요 뉴스가 없으면 빈 카드 박스가 남지 않게 컨테이너째 제거한다.
        container = first.find_parent(id="i4iie") or first.parent
        (container or first).decompose()
    second.decompose()
    mfds_html = group_html(rows, "mfds", publish_view, exclude=shown)
    mfds_shown = [x for x, _section in mfds_unique_sectioned(rows)]
    industry_html = group_html(
        rows, "industry", publish_view, exclude=shown + mfds_shown
    )
    replacements = {
        "company_news": company_cards(company),
        "mfds_all": mfds_html,
        "industry_all": industry_html,
    }
    for name, content in replacements.items():
        node = soup.select_one('[data-slot="' + name + '"]')
        if not node:
            raise MessageError('TEMPLATE_REQUIRED_SLOT_MISSING', diagnostic="Required HTML slot missing: " + name)
        node.clear()
        if content:
            node.append(BeautifulSoup(content, "html.parser"))
    title = soup.title
    issue_label = (
        ("제" + edition["issue_number"] + "호")
        if edition.get("issue_number")
        else edition["title"]
    )
    if not title and soup.head:
        title = soup.new_tag("title")
        soup.head.append(title)
    if title:
        title.string = (
            "MEDiTIP 뉴스레터 - "
            + issue_label
            + ("" if final else " [미확정 미리보기]" if preview else " [검토용]")
        )
    banner = soup.find(string=lambda s: s and "MEDITIP MVP 테스트" in s)
    if banner:
        banner.replace_with(
            ("MEDiTIP 뉴스레터 · " + issue_label)
            if publish_view
            else (
                "MEDiTIP 뉴스레터 편집 초안 · " + edition["title"] + " · 외부 발송 금지"
            )
        )
    approval_shown = list(shown)
    for slot, groups in (("clinical", ("clinical", "treatment")), ("drug", ("drug",))):
        node = soup.select_one('[data-approval-slot="' + slot + '"]')
        if node is None:
            raise MessageError('TEMPLATE_APPROVAL_SLOT_MISSING', diagnostic="Missing approval slot: " + slot)
        node.clear()
        for kind in groups:
            selected_rows = [
                r for r in rows if r["source_group"] == kind and r["include_detail"]
            ]
            table = approval_table(
                selected_rows, kind, publish_view, exclude=approval_shown
            )
            if table:
                approval_shown += selected_rows
                if kind == "treatment":
                    node.append(
                        BeautifulSoup(
                            '<p style="color:#2980b9;font-weight:bold"><a style="color:inherit" target="_blank" rel="noopener" href="'
                            + escape(
                                approval_search_url(
                                    "treatment",
                                    edition["period_start"],
                                    edition["period_end"],
                                ),
                                quote=True,
                            )
                            + '">치료목적 사용승인</a></p>',
                            "html.parser",
                        )
                    )
                node.append(BeautifulSoup(table, "html.parser"))
    for slot, heading in (
        ("company-heading", "이번 호 Meditip 주요 소식"),
        ("industry-heading", "한 주간 제약 산업 및 제도 업데이트"),
    ):
        node = soup.select_one('[data-heading-slot="' + slot + '"]')
        if node:
            node.clear()
            node.append(
                BeautifulSoup(
                    '<strong style="font: bold 19px Malgun Gothic,Arial,sans-serif;color:#2980b9">'
                    + txt(heading)
                    + "</strong>",
                    "html.parser",
                )
            )
    # 내용이 없는 섹션은 제목·빈 박스째 결과물에서 뺀다(안내는 화면 밖 메시지).
    if not company:
        heading = soup.select_one('[data-heading-slot="company-heading"]')
        if heading:
            heading.decompose()
        slot = soup.select_one('[data-slot="company_news"]')
        if slot:
            slot.decompose()
    if not tops and not mfds_html and not industry_html:
        heading = soup.select_one('[data-heading-slot="industry-heading"]')
        if heading:
            heading.decompose()
    # 내용이 없는 섹션은 제목·빈 박스째 뺀다. 빈 슬롯만 지우면
    # 앞뒤 구분선이 붙어 빈 박스처럼 보이므로 구분선도 정리한다.
    for name in ("mfds_all", "industry_all"):
        node = soup.select_one('[data-slot="' + name + '"]')
        if node is not None and not node.get_text(strip=True):
            node.decompose()
    for slot in ("clinical", "drug"):
        node = soup.select_one('[data-approval-slot="' + slot + '"]')
        if node is not None and not node.get_text(strip=True):
            # 슬롯 앞의 섹션 제목·안내 문단까지 함께 뺀다.
            prev = node.find_previous_sibling()
            while (
                prev is not None
                and prev.name in ("p", "div")
                and not prev.select_one("[data-slot],[data-approval-slot]")
            ):
                text = prev.get_text(" ", strip=True)
                if slot == "clinical" and ("임상시험승인현황" in text or not text):
                    gone = prev
                    prev = prev.find_previous_sibling()
                    gone.decompose()
                    continue
                if slot == "drug" and (
                    "주간 허가현황" in text or "주간허가현황" in text or not text
                ):
                    gone = prev
                    prev = prev.find_previous_sibling()
                    gone.decompose()
                    continue
                break
            node.decompose()

    # The industry heading covers TOP, MFDS and general industry news.
    # A divider within that group is meaningful only between populated parts.
    for divider_id, show in (
        ("ikozg", bool(tops and mfds_html)),
        ("i8ge7", bool((tops or mfds_html) and industry_html)),
    ):
        node = soup.find(id=divider_id)
        if node is not None and not show:
            node.decompose()

    # Original email dividers are border cells, not empty layout containers.
    # Collapse consecutive real dividers across empty wrappers, retaining the
    # divider closest to the next visible section and its original styling.
    builder = soup.select_one("#builder_box")
    if builder is not None:
        previous_divider = None
        for node in builder.find_all(recursive=False):
            if node.select_one('td[dataclass="border-type only"]'):
                if previous_divider is not None:
                    previous_divider.decompose()
                previous_divider = node
            elif node.get_text(strip=True) or node.find("img"):
                previous_divider = None
    for slot_name in ("logo", "banner", "footer"):
        node = soup.select_one('[data-image-slot="' + slot_name + '"]')
        if node is not None and not node.find("img") and not node.get_text(strip=True):
            node.decompose()
    # Only original section headings, not the record-specific links inserted above.
    for anchor in soup.find_all("a", href=True):
        label = anchor.get_text(" ", strip=True)
        path = urlsplit(anchor["href"]).path
        if (
            path == "/searchClinic"
            and label == "임상시험승인현황"
            and (anchor.find("strong") or anchor.find_parent("strong"))
        ):
            anchor["href"] = approval_search_url(
                "clinical", edition["period_start"], edition["period_end"]
            )
        elif (
            path == "/pbp/CCBAE01" and anchor.find("strong") and "주간허가현황" in label
        ):
            anchor["href"] = approval_search_url(
                "drug", edition["period_start"], edition["period_end"]
            )
    # Original 892 issue date/number is historic; it must not imply a new issued newsletter.
    for t in list(soup.find_all(string=True)):
        val = str(t)
        if "892호" in val and "발간수기" in val:
            t.replace_with("MEDiTIP 뉴스레터 · " + issue_label)
        elif "11월" in val and "둘째 주" in val:
            if "Meditip 주요" in val:
                t.replace_with("이번 호 Meditip 주요 소식")
            elif "산업" in val and "업데이트" in val:
                t.replace_with("제약 산업 및 제도 업데이트")
        elif "Copyright2015" in val:
            t.replace_with(
                "MEDiTIP 뉴스레터"
                if final
                else "MEDiTIP · 편집용 템플릿 / 법인 정보 확인 필요"
            )
    for a in soup.find_all("a", href=True):
        if a.get("href", "").strip() == "#":
            a.decompose() if publish_view else a.replace_with(
                BeautifulSoup(
                    '<span style="color:#607588">'
                    + txt(a.get_text(" ", strip=True))
                    + " (발송 시스템에서 설정)</span>",
                    "html.parser",
                )
            )
    if publish_view:
        for td in list(soup.select("td")):
            if "메일 수신을 원치 않으시면" in td.get_text(" ", strip=True):
                td.decompose()
        for t in list(soup.find_all(string=True)):
            if any(
                marker in str(t)
                for marker in (
                    "[원본 로고 이미지",
                    "[원본 배너 이미지",
                    "[담당자 연락처]",
                    "[담당자 이메일]",
                    "[수신거부]",
                    "[unsubscription]",
                )
            ):
                t.replace_with("")
    # 미리보기 iframe 안에서 열리면 차단되므로 외부 링크는 전부 새 창으로 연다.
    # 메일 HTML에서도 원문을 새 창으로 여는 것이 같은 방식이다.
    for a in soup.find_all("a", href=True):
        if urlsplit(a["href"]).scheme in ("http", "https"):
            a["target"] = "_blank"
            a["rel"] = "noopener"
    publication = soup.select_one("[data-publication-slot]")
    if publication:
        period = edition["period_start"] + " ~ " + edition["period_end"]
        label = (
            issue_label
            if edition.get("issue_number")
            or issue_label.replace(" ", "") != period.replace(" ", "")
            else ""
        )
        publication.string = " · ".join(
            x
            for x in (
                label,
                ("발행일 " + edition["publication_date"])
                if edition.get("publication_date")
                else "",
            )
            if x
        )
    html = str(soup)
    if "{{" in html and "}}" in html:
        raise MessageError('TEMPLATE_UNRESOLVED')
    return html

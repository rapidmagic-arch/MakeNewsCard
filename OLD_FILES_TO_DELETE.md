# 옛 파일 삭제 목록

구조 재편으로 새 위치에 복사된 원본이다. 새 구조의 Actions 및 실제 화면 검증 후 아래 목록의 93개 파일을 삭제했다. 삭제 목록은 변경 이력과 확인 기준으로 보관한다.

```bash
git rm editor.html
git rm -r assets templates
git rm meditip/ai_review.py meditip/app_config.py meditip/approval_live.py meditip/branding.py meditip/collect.py meditip/collect_approval.py meditip/collect_common.py meditip/collect_media.py meditip/collect_mfds.py meditip/company.py meditip/db.py meditip/edit.py meditip/edition.py meditip/library.py meditip/mail_templates.py meditip/managed_files.py meditip/metadata_quality.py meditip/preview.py meditip/render.py meditip/review.py meditip/review_groups.py meditip/server.py meditip/settings.py meditip/source_links.py meditip/ui_assets.py meditip/workflow.py
```

## 대상 상세

- `editor.html` → `meditip/ui/editor.html`
- `assets/editor.js`, `assets/editor.css` → `meditip/ui/assets/`
- `assets/covers/` 표지 60개 → `meditip/ui/assets/covers/`
- `assets/newsletter/` 이미지 3개 → `meditip/ui/assets/newsletter/` (SVG 내장본)
- `templates/892_slots_original.html` → `meditip/preview/templates/`
- `meditip/` 루트 옛 py 26개 → 기능 폴더(collect/review/edit/preview/settings/library/core) 안 새 파일. 호환 re-export 파일이므로, 삭제 전에 테스트 import 경로가 새 경로로 바뀌었는지 확인한다.

## 지우지 않는 것

- `main.py`, `windows_launcher.py`: 시작점은 루트 유지
- `config/`, `tests/`, `fixtures/`: 루트 유지
- `meditip/__init__.py`: 패키지 파일 유지

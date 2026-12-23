# MEDiTIP 뉴스레터 독립형 MVP

## 사용자 실행 — Windows x64 EXE

GitHub Actions의 성공한 `windows-package` 작업에서 `MakeNewsCard-Windows-x64` 산출물을 다운로드한다. 압축을 풀고 쓰기 가능한 폴더의 `MakeNewsCard.exe`를 실행하면 기본 브라우저에서 로컬 편집기가 열린다. Python, pip, Git 설치는 필요하지 않다. `.env.example`을 같은 위치에 `.env`로 복사하고 필요한 경우 `OPENAI_API_KEY`와 `OPENAI_MODEL`을 지정한다. 기존 시스템 환경변수가 우선한다. API 키가 없으면 수동 JSON 분석을 사용한다. 기존 DB 사용 시 프로그램을 종료한 뒤 `data/newsletter.db`와 필요한 `.env`를 동일 위치에 둔다. 별도 데이터 폴더는 `--data-dir`로 지정할 수 있다. 같은 작업 루트에 `files/branding`, `files/imports`, `files/exports`가 자동 생성된다. 사용자 등록 원본과 내보낸 파일은 여기에서 관리한다. 업그레이드 시 `data/`, `files/`, `.env`를 유지한다. 실행 파일은 코드 서명되지 않았으며 외부 배포 전 조직 보안 정책을 확인한다.

이하 버전별 설명 및 명령은 개발자용이며 이전 버전의 기록도 포함한다. 현재 사용자 조작은 `docs/user/USER_MANUAL.md`를 우선한다.

## 저장소 구성

- [사용자 매뉴얼](docs/user/USER_MANUAL.md)
- [개발 규칙](docs/development/CODING_RULES.md) · [검증 기록](docs/development/VALIDATION.md) · [프로그램 구조](docs/development/ARCHITECTURE.md)
- [과거 설계와 이관 이력](docs/archive/)
- requirements/ : 기본 실행, 개발·테스트, Windows 빌드 의존성
- meditip/ : 기능별 Python API·서비스와 화면별 JS 모듈
- tests/, fixtures/ : 회귀 테스트와 재현 샘플(실제 수집 결과가 아님)
- output/, data/, files/, dist/ : 실행·테스트로 생성되는 로컬 자료(버전 관리 제외)

## 실제 구현 범위

- 별도 AI 없이 실행되는 **공개 RSS/목록 메타데이터 수집 어댑터**, 원본·변경 버전·실행 상태를 저장하는 SQLite
- 기존 892호 메일을 기반으로 한 HTML 템플릿 재사용 (HD 기본 배너 및 브랜드 환경설정 연결)
- **동적 TOP 뉴스 건수**, 섹션별 목록, 수록 여부·순위·제목·요약을 수정하고 SQLite에 저장하는 로컬 웹 UI
- 규칙 기반 1차 추천(명시적으로 AI와 구분), 외부 ChatGPT가 분석한 JSON 제안 가져오기
- 이전 2차 테스트(7건) JSON으로 검증 가능한 재현용 샘플
- 명시적 확인 후 다이렉트센드 API 발송 요청, 로컬 수신자 관리 및 접수 이력 조회. 실제 배달 결과 수신·자동 재전송은 미지원. 원본 뉴스레터의 개인화 추적링크를 복제하지 않음.

## 개발자 Windows 실행

Python 3.10 이상 설치 후, 폴더에서 `start_windows.cmd` 실행. 설치가 끝나면 브라우저에 **http://127.0.0.1:8765/** 를 연다. 명령행으로 직접 하려면:

```powershell
py -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements/base.txt
.\.venv\Scripts\python.exe main.py init
.\.venv\Scripts\python.exe main.py seed-demo
.\.venv\Scripts\python.exe main.py serve
```

샘플 대신 새 회차를 만들 수 있다:

```powershell
.\.venv\Scripts\python.exe main.py edition w2026-48 --start 2026-11-23 --end 2026-11-29 --target 4
.\.venv\Scripts\python.exe main.py prepare w2026-48
.\.venv\Scripts\python.exe main.py serve --edition w2026-48
```

## 출처 수집 실행

`config/sources.yaml`에서 각 사이트·섹션·RSS 후보를 관리한다. `config/editorial.yaml`에서 섹션별 규칙 점수와 관심 키워드를 변경하고 `prepare`로 점수를 갱신한다. 기존 담당자 선택은 덮어쓰지 않는다. **수집 전 해당 사이트 이용조건과 접근 가능성을 확인**한다. 다음은 실제 시도하는 명령이며 테스트 환경에서는 외부 DNS 연결이 제한돼 실행 성공하지 못했다.

```powershell
.\.venv\Scripts\python.exe main.py collect --source press --method rss --start 2026-11-16 --end 2026-11-22
.\.venv\Scripts\python.exe main.py collect --source press --method board --start 2026-11-16 --end 2026-11-22 --max-pages 3
.\.venv\Scripts\python.exe main.py prepare w2026-48
```

RSS는 **신규 후보 발견**, 공개 목록은 **부분 수집**만 구현한 상태이며, 8개 식약처 게시판의 페이지네이션/목록 구조는 실제 사이트에서 실증하지 않았으므로 자동으로 `complete` 처리하지 않는다. 언론사도 첫 페이지 링크 메타데이터를 대상으로 하며 기사 원문 대량 수집은 하지 않는다.

**미구현 / 추가 실증 필요:** 의약품안전나라 최초·변경승인과 치료목적 사용승인의 모든 이벤트 공식 API/엑셀 커버리지, 의약품 주간 허가 데이터 표, 각 게시판 완전성 검사, 원문 첨부 파싱, 다이렉트센드 배달 결과 연동, ChatGPT 개인 계정의 로컬 DB 자동 직접 호출. 관련 사이트별 수집 전략은 `config/sources.yaml` 및 앞서 작성된 별도 설계 문서를 참고한다.

## 승인정보 CSV 가져오기 (수동 파일 경로)

공식 조회/엑셀 자료를 담당자가 CSV UTF-8 또는 CP949로 저장한 경우 다음을 사용할 수 있다. 데이터의 원본성과 누락 여부는 **별도 검증**해야 한다. 5개 임상시험 필드는 요청한 형태로 HTML 표에 들어간다.

```powershell
.\.venv\Scripts\python.exe main.py import-approval-csv .\approvals.csv --kind clinical
.\.venv\Scripts\python.exe main.py prepare demo-2026-11-16-22
.\.venv\Scripts\python.exe main.py export-html demo-2026-11-16-22
```

`--kind`는 `clinical`, `treatment`, `drug` 중 선택한다. 변경승인 여부 등 CSV의 개별 이벤트는 별도 레코드로 저장하되, 자동 공식 사이트 다운로드를 구현했다는 뜻은 아니다.

## GPT 추천 작업 (API 키 없이)

```powershell
.\.venv\Scripts\python.exe main.py export-ai demo-2026-11-16-22
```

명령이 출력한 `files/exports/<회차>/ai/candidates-<해시>.json`을 ChatGPT Work에 전달해 **근거에 맞는 분류와 요약 제안**을 요청하고, 다음 형식으로 JSON을 저장한다. 원본 데이터나 사용자 선택 결과는 이 과정에서 덮어쓰지 않는다.

```json
{
  "items": [
    {"id": "기존 레코드 ID", "section": "mfds.regulations", "summary": "확인된 사실만 요약", "score": 85, "reason": "의약품 규제 업데이트", "recommended": true}
  ]
}
```

```powershell
.\.venv\Scripts\python.exe main.py import-ai demo-2026-11-16-22 .\ai_review.json
```

수집된 전체 자료는 `data/newsletter.db`에 저장되며, GPT 제안의 점수는 사용자 편집을 대체하지 않는다. HTML은 로컬 웹 화면에서 받거나 다음과 같이 생성한다.

```powershell
.\.venv\Scripts\python.exe main.py export-html demo-2026-11-16-22
```

## 운영 유의사항

- SQLite DB 파일을 Git에 커밋하지 않는다.
- 로컬 서버는 `127.0.0.1`에만 바인딩되며, 상태 수정 요청에는 세션 토큰이 필요하다. 인터넷에 서버를 직접 공개하지 않는다.
- 자동 예약은 **Windows 작업 스케줄러에 수집 명령을 등록하는 방식**을 권고하며, 이 패키지는 스케줄을 자동 생성하지 않는다.
- 샘플 7건은 2026-11-16~22의 **일부 테스트 자료**다. 실제 전체 수집이나 원문 재검증을 뜻하지 않는다.
- TOP 선택과 식약처 상세 포함은 별도다. 원본 892호의 회사/임상/의약품 허가 영역은 정보가 없을 때 미수집을 숨기지 않도록 설계해야 하며 이 MVP에서는 임상 영역을 미연동으로 표시한다.

## v0.5 기사 검토 작업대·회차 정확성 개선

`docs/archive/REVIEW_WORKFLOW_V05.md`에서 목표, 영향도, 단계별 체크리스트 및 미검증 항목을 확인할 수 있다.

- 주차별 원본 후보/회차별 수집 이력을 별도 관리하고 **신규 수집에 귀속된 날짜 미확인 원본만** 해당 회차 검토 후보로 등록한다.
- GPT·규칙 추천은 **승인 전 제안**이다. 수록, 발행 분야, 발행 요약은 개별 또는 일괄 승인으로 반영한다.
- 기사 검토 작업대의 `추천 후보`, `추가 검토`, `그 외`, `수록 목록`, `전체`를 사용한다. 여러 페이지를 걸친 선택 후 **선택 기사 수록/제외** 가능하다.
- `이 분야 추천 후보 일괄 수록`은 **현재 분야의 모든 추천 후보**, `선택 기사 수록`은 **선택한 ID만** 적용한다.
- 왼쪽 목록에서 하나의 기사를 열면 오른쪽에서 원본/제안/발행 내용을 분리하여 편집할 수 있고, 미저장 문구 이동 전에 확인한다.
- 최종 HTML/미리보기는 AI 제안만으로 문구를 삽입하지 않으며, 식약처 섹션 간 동일 게시물을 중복 노출하지 않는다.
- 892호 이메일 HTML 레이아웃과 필수 자료 보존 규칙은 유지한다. 화면 CSS는 `meditip/ui/assets/editor.css`에서 관리한다.

## v0.6: 고정형 기사 작업대와 사용자 추천 그룹

- 1060px 이하 화면에서는 기사 목록의 항목을 클릭하면 아래로 스크롤하지 않고 측면 상세 편집 패널을 열어 검토함. 닫기·Escape 지원, 저장하지 않은 편집 내용 보호.
- TOP 선정은 접이식 보조 영역으로 옮기고 `출력 미리보기` 바로가기 제공.
- 환경설정에서 추천 그룹명·키워드·추천 여부를 추가/수정/삭제하고 4개 기존 뉴스레터 발행 섹션 중 하나로 매핑. 기존 892호 출력 구조는 불변.
- 규칙 변경 뒤 `현재 초안에 분류 제안 다시 계산`을 눌러 반영. 사용자 수록 결정·최종 제목·요약·분야 편집을 덮어쓰지 않음.
- 초기 YAML 추천 키워드로 한 번만 SQLite 그룹을 초기화하며, 이후에는 DB에서 관리. 별도의 API 키 없이 사용 가능. GPT 분류는 기존 기능으로 별도 호출.
- 상세 설계 및 작업 범위: `docs/archive/REVIEW_GROUPS_V06.md`.

## v0.7: .env 설정·뉴스레터 보관함·기사 카드 탐색

1. 루트의 `.env.example`을 `.env`로 복사하고 실제 `OPENAI_API_KEY`를 입력한다. `OPENAI_MODEL`은 선택 항목으로, 미설정 시 `gpt-4.1-mini`를 사용한다. `start_windows.cmd` 또는 `python main.py ...` 실행 시 `.env`를 자동 로드하며 **이미 존재하는 OS 환경변수가 우선**한다. `.env`는 Git 커밋 대상에서 제외한다. 반드시 서버를 재시작해야 적용된다.
2. `뉴스레터 보관함`에는 확정본을 기본으로, 12개씩 카드 페이지네이션·제목/번호/기간 검색·HTML 조회/다운로드를 제공한다. 확정본은 `edition_confirmations.html` 스냅샷으로 읽는다. **보관함 조회는 편집 회차를 변경하지 않는다.** 초안 필터에서는 별도 `이어서 편집`을 눌렀을 때만 회차가 전환된다.
3. 상단의 전역 회차 콤보는 제거하고 **기사 검토·미리보기에서만 `회차 변경` 대화상자**를 제공한다. 환경설정은 전역 추천 그룹에 영향을 주므로 회차를 선택하지 않는다. 회차 확정 및 편집 잠금 동작은 유지한다.
4. `기사 검토·편집`에서 `추천 카드 보기 ↔ 목록 보기`를 전환한다. 카드 탐색은 수동 이전/다음이며 자동 회전하지 않는다. 카드의 **상세 검토**는 기존 편집 패널, **원문 보기**는 출처 사이트 새 탭으로 연결한다. 수백 건 다중 선택은 기존 목록 모드가 적합하며 그대로 유지했다.
5. 공개 목록에서 링크 전체 본문이 제목처럼 들어오면 전용 제목 요소를 우선 사용한다. 추출할 제목이 긴 텍스트뿐이면 `[제목 확인 필요]`로 표시하고 원본 링크 텍스트를 메타데이터에 보존한다. 불확실한 제목은 추천 일괄 수록에서 제외하고 수동 검토로 돌린다. **기존에 수집된 긴 제목은 자동으로 변경하지 않는다.** 기사 날짜는 구조화된 날짜 요소를 우선하며 없으면 `날짜 미확인`으로 남긴다.

### Windows 로컬 API 키 설정

```powershell
Copy-Item .env.example .env
notepad .env
.\start_windows.cmd
```

`.env`는 평문 비밀정보 파일이므로 공유하거나 업로드하지 않는다. UI에는 키 값이 아닌 연결 설정 여부만 표시한다. API 분석은 별도 버튼을 눌러야 실행되며 GPT 추천이 기사 수록을 자동 확정하지 않는다.

## v0.8: 회차별 뉴스레터 출력 템플릿

- **미리보기·확정** 화면의 `뉴스레터 출력 템플릿` 콤보박스에서 **템플릿 1(기존 892호)** 또는 **템플릿 2(Outlook 정적 2열 뉴스카드)**를 선택한다.
- 선택값은 해당 회차 `editions.template_id`에 보존한다. 기존 회차는 `classic` 기본값으로 유지되고, 이미 확정된 뉴스레터 HTML 스냅샷은 바뀌지 않는다.
- 선택 후 미리보기와 HTML 다운로드, 최종 확정 시 동일한 형식을 사용한다. 확정된 회차에서는 변경할 수 없다.
- 템플릿 2는 HTML 테이블과 인라인 CSS만 사용하며 스크립트·회전 애니메이션·외부 CSS가 없다. Outlook 버전별 실사용 렌더링 검증은 별도로 필요하다.


## v0.9 편집 작업대 변경
- 주요 뉴스 TOP 후보와 출력 상한을 분리: 순위 상위 고유 후보만 두 템플릿에서 출력하며 예비 후보는 보존한다.
- 시작 화면은 자료 수집, 확정본은 뉴스레터 보관함에서 조회하고, 검토 화면은 대기열 및 필터 중심, 최종 수집 결과는 자료 수집 화면에서 수집원별로 조회한다.
- 반복 수집 결과는 신규/기존 동일/변경 저장과 회차 신규 연결을 구별한다.

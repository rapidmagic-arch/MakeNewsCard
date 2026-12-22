# ChatGPT Work / Codex 인계

## 목표
기존 892호 뉴스레터 HTML을 기반으로 한 독립형 수집·편집 프로그램을 개발한다. 본 패키지 `v0.1`은 최초 실행 가능한 MVP이며 실제 발송 기능은 없다.

## 시작
1. 이 ZIP을 **사용자가 지정한 로컬 프로젝트 경로**에 압축 해제한다. 예시 경로를 확정 경로로 취급하지 않는다.
2. Windows에서 `start_windows.cmd`를 실행한다. 이 스크립트는 **새 DB에만** 예제 7건을 넣는다.
3. `http://127.0.0.1:8765/`에서 기사 선택·순위 변경·요약 수정 후 HTML을 내려받는다.
4. 업무용 신규 실행에서는 `python main.py edition <ID> --start <YYYY-MM-DD> --end <YYYY-MM-DD>`로 회차를 등록하고, 수집/가져오기 후 `prepare`를 실행한다.

## 현재 구조
- `config/sources.yaml`: 외부 수집 URL/게시판 설정 (이전 수집전략 문서에서 채택; 실증 미완료 포함)
- `config/editorial.yaml`: 섹션별 우선순위·관심 키워드 설정 (예시 점수, 자동 제외 필터 아님)
- `meditip/collect/runner.py`: RSS/공개 목록 메타데이터 수집, 이전 JSON/승인 CSV 가져오기
- `meditip/core/db.py`: SQLite 원본·수집실행·버전·회차·편집 선택 저장
- `meditip/review/review.py 및 meditip/edit/edit.py`: 규칙 기반 추천, 사용자 선택 보존, GPT 제안 가져오기
- `meditip/core/server.py` + `meditip/ui/editor.html`: localhost 편집 화면
- `meditip/preview/preview.py`: 892호 재사용 HTML / 가변 주요 뉴스 건수 / 승인 CSV 표
- `tests/test_mvp.py`: 11개 단위 테스트
- `fixtures/`: 과거 수집 테스트 데이터 **7건, 실시간이 아님**

## 다음 개발 대상(확인 필요)
1. 식약처 8개 게시판의 실제 페이지·RSS 매칭 및 수집 완전성 검증
2. 언론사별 허용된 수집 범위·페이지네이션·날짜·본문 URL 파서 실증
3. 의약품안전나라 API·엑셀 승인 이벤트와 허가 정보 연결
4. 검증된 원자료 기반 GPT 분류·요약 자동 연결 방식 결정 (개인 ChatGPT 계정=API 사용권이 아님)
5. 사내 승인된 브랜드 리소스·DirectSend 발송용 HTML 확인 (발송 자동화는 범위 밖)

## 권한 및 품질
- 원본 데이터는 편집 때문에 삭제하지 않는다. 사용자 선택은 별도 저장한다.
- 수집 실패가 발생하면 `failed`, 부분 수집이면 `partial`, 실제 0건과 구분한다.
- 원본 링크·날짜·변경승인 구분을 유지한다. 확인되지 않은 내용은 생성하지 않는다.
- 메일 발송·외부 공유·배포·DB 공개는 진행하지 않는다.

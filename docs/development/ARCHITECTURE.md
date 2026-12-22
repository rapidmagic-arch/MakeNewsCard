# MakeNewsCard 프로그램 구조

## 실행 흐름

Windows 실행 파일 또는 CLI -> localhost HTTP 서버 -> 기능별 API -> 도메인 서비스 -> SQLite 및 사용자 파일.

- `main.py`, `windows_launcher.py`: CLI·EXE 진입점. 사용자 데이터 경로를 유지한다.
- `meditip/core/server.py`: 의존 객체 구성, 기능별 라우트 등록, 서버 시작·종료.
- `meditip/core/http.py`: localhost·토큰·Origin 검사, 요청 크기 제한, 정적 자산 제공과 HTTP 오류 처리.
- `meditip/core/server_context.py`: 서버별 상태와 의존성.
- `meditip/core/jobs.py`: 수집·승인 조회·AI 분석 작업 시작, 상태 조회 및 종료. 작업 시작과 결과 전환은 같은 잠금으로 제어한다.
- `meditip/core/db.py`: SQLite 연결, 트랜잭션 성공/롤백, 연결 종료.
- `meditip/core/edition_state.py`: 초안만 수정할 수 있다는 공통 규칙.

## 기능 구분

| 기능 | 폴더 | 책임 |
|---|---|---|
| 자료 수집 | collect | 수집원·공식 승인 조회·CSV 등록 및 파싱 |
| 기사 검토 | review | 규칙·AI 제안, 추천 그룹, 일괄 검토 |
| 기사 편집 | edit | 회차, 수록·순위·직접 편집, 확정 스냅샷 |
| 미리보기 | preview | 공통 기사 선택·중복 제거, HTML 및 메일 양식, 확정·내보내기 API |
| 뉴스레터 보관함 | library | 확정 회차 목록·검색·보관 HTML |
| 환경설정 | settings | 수집원 주소, 브랜드, 연락처·발송 양식 환경 |

각 기능의 `api.py`는 HTTP 인터페이스이고, 수집·편집·출력 규칙은 도메인 서비스에 둔다. 기능 패키지는 와일드카드 import 없이 필요한 모듈에서 명시적으로 가져온다. 공통 출력 규칙은 `preview/content.py`에서 공유한다.

## 화면 코드

`meditip/ui/assets/modules/`는 shared, library, collect, review, preview, settings로 분리되어 있다. 공유 상태와 화면별 상태는 각각 state 파일에 둔다. `core/ui_assets.py`의 명시적 SCRIPT_FILES 순서로 단일 classic script를 조립하고 `editor.js`에서 앱을 시작한다. 별도의 프런트엔드 빌드 도구 없이 기존 URL과 오프라인 브라우저 테스트를 유지한다. 새 JS 파일을 만들면 매니페스트와 회귀 테스트를 함께 갱신한다.

## 검증과 배포

- 기본 실행: `requirements/base.txt`
- 개발 테스트: `requirements/dev.txt`
- Windows EXE: `requirements/build.txt`와 기본 의존성
- 테스트에는 실제 업무 데이터 대신 fixtures 및 임시 SQLite를 사용한다.
- EXE에는 UI와 미리보기 템플릿, config만 데이터 자산으로 패키징한다. 문서·테스트·fixture·생성물은 포함하지 않는다.
- 배포 ZIP에는 사용자 매뉴얼과 .env.example을 함께 넣는다.

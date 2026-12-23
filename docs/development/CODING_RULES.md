# 코딩 규칙

이 프로젝트의 파이썬 코드 작성·수정 기준이다. 작업 전에 이 파일을 읽고, 어긋난 기존 코드는 동작을 바꾸지 않는 범위에서 이 기준에 맞춘다.

## 지킬 것

- 파일명은 [PEP 8](https://peps.python.org/pep-0008/#package-and-module-names), [Google JavaScript Style Guide](https://google.github.io/styleguide/jsguide.html#file-name)에 따라 짧은 소문자와 필요할 때 밑줄을 사용한다. 역할이 드러나는 이름을 붙이되, 기능 경계가 분명한 `api.py`, `state.js`는 통일한다.
- 명명(PEP 8): 변수·함수·모듈은 `snake_case`, 클래스는 `PascalCase`, 상수는 `UPPER_SNAKE_CASE`, 내부 전용 이름은 앞에 `_`를 붙인다.
- 들여쓰기는 공백 4칸. 한 줄에 한 문장만 쓴다. 세미콜론으로 문장을 잇지 않는다.
- 함수는 한 가지 일만 한다. 같은 코드가 두 번 이상 반복되면 공통 함수로 뺀다(DRY).
- 의미 있는 숫자·문자열(타임아웃, 상한, 페이지 수, 길이 제한 등)은 이름 있는 상수로 파일 상단에 둔다. 같은 값을 여러 곳에 직접 쓰지 않는다.
- 설정처럼 사용자가 바꿀 수 있는 값은 코드에 박지 않고 설정 파일·환경 변수로 뺀다.
- 에러는 구체적인 예외 타입으로 잡는다. 잡은 에러는 사용자에게 보여줄 문구나 기록으로 남긴다.
- 에러 문구 만들기는 공통 함수 한 곳에서 한다. 예외 타입 이름과 메시지 길이 제한을 곳마다 다르게 쓰지 않는다.
- 파일·네트워크 자원은 `with`로 열고 닫는다.
- 입력값은 받는 즉시 형식과 범위를 검사한다.
- 주석은 코드가 무엇을 하는지가 아니라 왜 그렇게 했는지를 적는다.
- import는 표준 라이브러리 → 외부 패키지 → 프로젝트 순서로 묶는다.

## 하지 말 것

- 빈 `except:`로 모든 예외를 삼키지 않는다. `KeyboardInterrupt`까지 잡혀 디버깅이 불가능해진다.
- `except Exception: pass`처럼 에러를 조용히 버리지 않는다. 무시해야 하면 이유를 주석으로 남긴다.
- 매직 넘버를 코드 곳곳에 직접 쓰지 않는다. `0`, `1`처럼 의미가 자명한 값은 예외다.
- 하드코딩한 경로·주소·포트·제한값을 여러 파일에 흩어 두지 않는다.
- 가변 객체(`[]`, `{}`)를 함수 기본 인자로 쓰지 않는다.
- `== None`, `== True`로 비교하지 않는다. `is None`, 값 자체의 참·거짓으로 판단한다.
- `from module import *`를 쓰지 않는다.
- 동작 변경과 구조 정리를 한 커밋에 섞지 않는다. 리팩토링은 동작이 그대로임을 테스트로 확인한다.
- 확인하지 않은 코드를 완료라고 하지 않는다. 실제 실행·테스트 결과를 보고한다.

## 이 프로젝트 적용

- 수집 한도는 `meditip/collect/source_profiles.py`, HTTP 타임아웃·응답 제한은 `meditip/collect/http_client.py`에서 관리한다.
- 사용자 안내·오류·상태·버튼 문구는 `meditip/core/messages.py`에서 관리한다. Python은 `message()` 또는 `MessageError`, JS는 `uiText()`, HTML은 `__MSG_코드__`를 사용한다. 기사 원문, 사용자 입력, 데이터 식별자와 표시 형식은 메시지로 취급하지 않는다.
- API 실패는 안정적인 `error_code`와 안내 문구로 반환하고, 상세 오류는 민감값을 제거하여 진단 로그로 분리한다. 수집 경고는 메시지 코드와 심각도를 함께 기록한다.
- 신규 수집원은 `config/sources.yaml`에서 기존 기사 파싱(`parse`), 페이지 이동(`pagination`), 날짜 추출(`date_strategy`)을 독립적으로 선택한다. 날짜 변환은 `collect/strategies/date_parsing.py`에서 공통 처리한다. 공식 승인·허가는 `collect/adapters/approval_records.py`에서 독립 검증한다.
- 화면별 코드는 `meditip/` 아래 기능 폴더(collect/review/edit/preview/settings/library/core/ui)에 둔다. 새 파일을 루트나 meditip 루트에 만들지 않는다.
- API 핸들러는 기능별 `api.py`, 공통 HTTP 접근 제어와 서버 상태 관리는 core에 둔다.
- DB 연결은 `with connect(...)`를 사용하여 성공 시 커밋, 오류 시 롤백, 종료 시 연결을 닫는다.
- 화면별 JS 변경은 `ui/assets/modules/` 및 `core/ui_assets.py`의 매니페스트에 반영한다.

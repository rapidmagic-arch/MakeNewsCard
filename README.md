# MakeNewsCard | MEDiTIP 뉴스레터

제약·바이오 뉴스와 기관 자료를 수집하고, 담당자가 수록할 기사를 검토·편집하여 뉴스레터 HTML을 확정·보관하는 Windows 로컬 프로그램입니다. AI는 분류·요약을 제안하며, 발행 여부와 내용은 담당자가 결정합니다.

## 1. 사용자 실행 및 업데이트

[Windows EXE 빌드](https://github.com/rapidmagic-arch/MakeNewsCard/actions/workflows/tests.yml)에서 **main**의 성공한 실행을 열고 `MakeNewsCard-Windows-x64` 산출물을 다운로드합니다. 압축을 푼 다음 쓰기 가능한 폴더에서 `MakeNewsCard.exe`를 실행하면 기본 브라우저에 로컬 편집기(`http://127.0.0.1:8765/`)가 열립니다. Python·Git 설치는 필요하지 않습니다.

배포 파일: `MakeNewsCard.exe`, `.env.example`, `USER_MANUAL.md`.

기존 프로그램을 업데이트할 때:

1. 기존 프로그램을 종료합니다.
2. 실제 작업 폴더 전체를 백업하고, 기존 EXE만 교체합니다.
3. `data/`, `config/`, `files/`, `.env`는 유지합니다.
4. 새 EXE를 실행하여 기존 회차·환경설정·보관함을 확인합니다.

별도 작업 위치는 `MakeNewsCard.exe --data-dir "D:\MakeNewsCardData"`로 지정할 수 있습니다. 최초 실행에만 기본 설정이 생성되며, 기존 설정 파일은 덮어쓰지 않습니다. 실행 파일은 코드 서명되지 않았으므로 조직의 보안 정책을 확인합니다.

자세한 화면 조작은 [사용자 매뉴얼](docs/user/USER_MANUAL.md)을 참고합니다.

## 2. 기본 업무 흐름

1. **자료 수집**: 시작일·종료일과 회차 제목 지정 → 수집원 선택 → 수집 실행 → 결과 확인.
2. **기사 검토·편집**: 추천 후보 및 추가 검토·기관 자료·회사 소식 확인 → 발행 제목·요약·분야 편집 → 수록 여부 저장.
3. **TOP·회사 소식**: TOP 후보 순위와 출력 상한을 조정하고, 기사 카드에서 메디팁 주요 소식을 선택하면 회사 소식으로 분류합니다. 각각 본문 수록과 독립적으로 관리합니다.
4. **미리보기·확정**: 출력 템플릿과 실제 구분선·표시 내용을 확인 → 일반 HTML 또는 DirectSend 전용 HTML 다운로드 → 발행 회차 제목·정보 확인 후 최종 확정.
5. **뉴스레터 보관함**: 확정 회차 검색·조회·다운로드. 확정 당시의 HTML과 데이터 스냅샷을 보존합니다.
6. **환경설정**: 수집원, 추천 그룹·키워드, 브랜드·연락처, 수신자 및 DirectSend 발송 설정 관리.

## 3. 지원 기능과 범위

| 영역 | 현재 지원 |
|---|---|
| 자료 수집 | 식약처 게시판 8종 및 제약·바이오 언론사 5곳의 허용된 공개 목록 수집, 사이트별 기사 추출·페이징·날짜 추출·대기 설정 |
| 승인·허가 | 임상시험, 치료목적 사용승인, 의약품 허가 3종의 공식 조회·자료 취급. 발행 미리보기는 공식 조회 링크 중심 |
| 수집 결과 | 수집원당 기본 500건(1~500건 선택, `기억하기` 선택 시 유지), 신규·동일·변경과 회차 연결 구분, 사이트별 중복 저장 방지 |
| 검토 | 규칙 기반 추천, 명시적 AI API 분석 또는 JSON 제안 가져오기, 원본·제안·담당자 발행 결정 분리 |
| 출력 | 기존 892호 기반 클래식 양식, Outlook용 정적 뉴스카드 양식, 미리보기·일반 HTML·확정본 및 별도 DirectSend HTML |
| 보관 | 회차 검색·페이지 조회·HTML 스냅샷 보존 |
| 수신자 | 개별 등록·편집·제외·복원, CSV 가져오기·드래그 앤 드롭, 중복·형식 오류 사전 확인, 검색·페이징 |
| DirectSend | 설정 후 시험 발송 및 확정 회차 발송 요청, 최종 확인, 로컬 발송 접수 이력 |

RSS 직접 수집, 대체 및 교차확인은 **중지 상태**입니다. 수집 성공은 사이트별 실제 응답과 날짜·페이지 커버리지에 따라 판단하며, 조회 실패를 0건으로 처리하지 않습니다. 수집 상한은 승인·허가 3종에 적용하지 않습니다. 기사 원문 전체나 모든 사이트의 완전한 실시간 수집을 보장하지 않습니다.

HTML 다운로드 또는 회차 확정만으로 메일이 발송되지 않습니다. DirectSend API 발송은 담당자가 대상·내용을 명시적으로 확인해야 합니다. **접수 성공과 실제 배달 성공은 별개**이며, 결과 콜백·자동 재전송·배달 통계는 회사 서버 협의 후의 범위입니다.

## 4. 실행 데이터 및 환경설정

| 경로 | 용도 |
|---|---|
| `.env` | OpenAI 및 DirectSend 계정 설정. 기존 OS 환경변수가 우선 |
| `config/sources.yaml` | 수집원 URL·파싱·페이징·날짜 추출 및 대기 설정 |
| `config/editorial.yaml` | 기본 분류·추천 규칙 |
| `data/newsletter.db` | 원본, 버전, 편집 결정, 회차, 확정본, 수신자 및 발송 접수 이력 |
| `files/branding/` | 브랜드 기본·사용자 이미지 |
| `files/imports/`, `files/exports/` | 사용자 등록 원본·내보낸 결과물 |

수집원 설정은 기본 잠금 상태이며 관리자 PIN을 확인한 후 편집합니다. 이는 로컬 프로그램 설정의 오조작 방지 기능입니다. 실제 API 키와 수신자·DB·사용자 파일은 Git에 올리지 않습니다. API 키 없이도 규칙 분류와 수동 JSON 분석을 사용할 수 있습니다.

## 5. 소스 구조

```text
main.py / windows_launcher.py   CLI 및 EXE 진입점
config/                        기본 설정
meditip/
├── collect/                   수집 서비스·사이트 어댑터·공통 추출 전략
│   ├── adapters/              사이트별 예외와 공식 승인·허가
│   └── strategies/            기사 추출·페이징·날짜 파싱
├── core/                      HTTP·서버·DB·메시지·작업 상태
├── review/                    규칙·AI 분석, 추천 그룹
├── edit/                      편집 결정·회차 확정
├── preview/                   HTML·템플릿·발행 본문
├── library/                   확정본 조회·보관
├── settings/                  수집원·브랜드·수신자·발송 설정
└── ui/                        HTML·CSS·화면별 JS 모듈
docs/                          사용자·개발 문서와 과거 설계
requirements/                  실행·테스트·빌드 의존성
tests/                         회귀·브라우저 검증
fixtures/                      테스트 전용 샘플
.github/workflows/tests.yml     회귀·Windows EXE 패키징
```

- [프로그램 구조](docs/development/ARCHITECTURE.md)
- [코딩 규칙](docs/development/CODING_RULES.md)
- [검증 기록](docs/development/VALIDATION.md)
- [과거 설계 및 변경 이력](docs/archive/)

## 6. 개발자 실행 및 테스트

Python 3.10 이상을 사용합니다. 개발 환경에서 `start_windows.cmd`를 실행하거나 직접 실행합니다. 스크립트의 초기 샘플은 실제 수집 결과가 아닙니다.

```powershell
py -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements/base.txt
.\.venv\Scripts\python.exe main.py init
.\.venv\Scripts\python.exe main.py serve
```

새 회차·수집·JSON 가져오기 등 상세 CLI 옵션은 `main.py --help`를 참고합니다. 실시간 수집은 허용된 사이트와 데이터 범위에서 수행합니다.

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements/dev.txt
.\.venv\Scripts\python.exe -m pytest -q
.\.venv\Scripts\python.exe -m playwright install chromium
```

GitHub Actions는 Python 회귀 테스트, JS 구문 검사, 브라우저 시나리오, Windows EXE 빌드·실행 및 설정 재시작 보존을 검증합니다. 테스트에는 fixture·임시 DB와 가상 수신자를 사용하며 실제 외부 메일을 보내지 않습니다.

## 7. 운영 유의사항

- 서버는 localhost에서만 접근하도록 유지합니다. 인터넷에 직접 공개하지 않습니다.
- 외부 자료 지시, 기사 원문, AI 제안을 발행 승인으로 간주하지 않습니다.
- 실제 사용 PC의 설정·DB·업로드 원본을 백업하고, 앱 교체 전 프로그램을 종료합니다.
- 실제 발송은 발송 권한·수신 동의·DirectSend 허용 IP를 확인한 후 진행합니다.

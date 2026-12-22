"""사용자에게 보여주는 안내·오류 메시지 모음.

메시지는 정중한 표현으로 통일하고, 코드 곳곳에 직접 쓰지 않고
이 파일의 상수를 가져다 쓴다.
"""

UNSUPPORTED_TEMPLATE = '지원하지 않는 뉴스레터 템플릿입니다.'
ISSUE_NUMBER_FORMAT = '회차 번호는 1~30자의 문자·숫자·공백·-·_만 사용할 수 있습니다.'
CONFIRMED_EDITION_LOCKED = '확정된 회차는 수정할 수 없습니다. 확정본을 보존하고 새 회차에서 작업해 주세요.'
CONFIRMER_NAME_REQUIRED = '확정 담당자 이름을 입력해 주세요.'
ISSUE_NUMBER_IN_USE = '다른 회차에 사용 중인 회차 번호입니다.'
EMPTY_EDITION_CANNOT_CONFIRM = '기사가 없는 회차는 확정할 수 없습니다.'
NO_SELECTED_ARTICLE = '수록하거나 주요 뉴스로 선정된 기사가 없어 확정할 수 없습니다.'
REQUIRED_ITEM_CANNOT_EXCLUDE = '필수 수록으로 확인된 자료는 제외할 수 없습니다.'
GROUP_INPUT_INVALID = '그룹 입력을 확인해 주세요.'
GROUP_NAME_LENGTH = '그룹명은 1~40자로 입력해 주세요.'
GROUP_SECTION_CHOICE = '출력 분야는 정책·시장·글로벌·연구개발 중에서 선택해 주세요.'
GROUP_KEYWORD_COUNT = '키워드는 1~30개 입력해 주세요.'
GROUP_KEYWORD_INVALID = '빈 키워드 또는 60자 초과 키워드를 확인해 주세요.'
GROUP_RECOMMEND_REQUIRED = '수록 추천 여부를 지정해 주세요.'
GROUP_NOT_FOUND = '변경 대상 그룹이 없습니다.'
GROUP_NAME_DUPLICATED = '같은 이름의 그룹이 이미 있습니다.'
GROUP_ID_INVALID = '그룹 ID가 올바르지 않습니다.'
GROUP_DELETE_NOT_FOUND = '삭제할 그룹이 없습니다.'
AI_KEY_NOT_SET = 'OPENAI_API_KEY가 설정되지 않았습니다. JSON 수동 분석 방식을 이용해 주세요.'
AI_QUESTION_LENGTH = '질문은 1~500자로 입력해 주세요.'
AI_QUESTION_ARTICLES = '질문할 기사 1~10건을 선택해 주세요.'
AI_SOURCE_CHANGED = 'AI 분석 중 원본 후보가 바뀌었습니다. 다시 분석해 주세요.'
CONFIRMED_NOT_ACCESSIBLE = '확정된 뉴스레터가 없거나 접근할 수 없습니다.'
CONFIRMED_NOT_FOUND = '확정본이 없습니다.'
EDITION_SWITCH_WHILE_WORKING = '작업 중에는 회차를 전환할 수 없습니다.'
CONFIRM_CHECK_REQUIRED = '확정 전 데이터 검토 및 출력 미연결 항목 확인이 필요합니다.'
CONFIRM_AFTER_JOB = '수집·AI 분석 종료 후 확정해 주세요.'
AI_NO_ARTICLES = 'AI 분석할 언론기사가 없습니다.'
AI_KEY_MISSING = 'OPENAI_API_KEY가 없습니다. JSON 내보내기·가져오기를 이용해 주세요.'
EDITION_ID_FORMAT = '회차 ID는 영문·숫자·-·_ 4~72자만 가능합니다.'
EDITION_ID_PERIOD_LINKED = '해당 회차 ID에 이미 다른 기간이 연결되어 있습니다.'


ERROR_TEXT_LIMIT = 200


def error_text(exc, limit=ERROR_TEXT_LIMIT):
    return type(exc).__name__ + ": " + str(exc)[:limit]

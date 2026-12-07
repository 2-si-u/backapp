import re

LIKE_ESCAPE = "\\"


def like_contains(column, text: str):
    """부분 일치 검색. 입력의 %, _ 는 와일드카드가 아니라 글자로 취급합니다."""
    escaped = text
    for char in (LIKE_ESCAPE, "%", "_"):  # 이스케이프 문자 자신을 먼저 처리해야 한다
        escaped = escaped.replace(char, LIKE_ESCAPE + char)
    return column.ilike(f"%{escaped}%", escape=LIKE_ESCAPE)


def id_from(text: str) -> int | None:
    """검색어의 숫자만 뽑아 BIGINT 범위 안의 id 로 바꿉니다. 없거나 너무 길면 None."""
    digits = re.sub(r"\D", "", text)
    return int(digits) if digits and len(digits) <= 18 else None

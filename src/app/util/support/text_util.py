"""외부에서 받은 글과 주소를 화면에 내보내기 전에 안전하게 바꾼다."""
import re
from html.parser import HTMLParser

# 태그를 지울 때 줄바꿈을 넣을 태그
_BLOCK_TAGS = {"br", "p", "div", "li", "tr", "table", "ul", "ol", "h1", "h2", "h3", "h4"}
# 태그를 지운 뒤에도 태그의 시작처럼 보이는 "<" (예: 닫히지 않은 "<img ...")
_TAG_START = re.compile(r"<(?=[a-zA-Z!/?])")
# http(s) 없이 적힌 주소 (예: www.example.or.kr/path)
_BARE_DOMAIN = re.compile(r"^[a-zA-Z0-9-]+(\.[a-zA-Z0-9-]+)*\.[a-zA-Z]{2,}([/?#]\S*)?$")


class _TextExtractor(HTMLParser):
    def __init__(self):
        super().__init__()  # &lt; 같은 표기는 글자로 바꿔 준다.
        self.parts: list[str] = []
        self.skip = 0  # script·style 안에 있으면 1 이상

    # 여는 태그: script·style 은 내용까지 버린다.
    def handle_starttag(self, tag, attrs):
        if tag in ("script", "style"):
            self.skip += 1
        elif tag in _BLOCK_TAGS:
            self.parts.append("\n")

    # 닫는 태그
    def handle_endtag(self, tag):
        if tag in ("script", "style"):
            self.skip = max(0, self.skip - 1)
        elif tag in _BLOCK_TAGS:
            self.parts.append("\n")

    # 태그가 아닌 글자
    def handle_data(self, data):
        if not self.skip:
            self.parts.append(data)


# HTML 을 지우고 일반 글자만 남긴다. "<지원대상>" 같은 한글 괄호 표기는 그대로 둔다.
def to_plain_text(value: str | None) -> str | None:
    if value is None:
        return None
    parser = _TextExtractor()
    parser.feed(value)
    parser.close()
    text = _TAG_START.sub("＜", "".join(parser.parts)).strip()
    return text or None


# http/https 주소만 통과시킨다. javascript: 같은 주소나 주소가 아닌 글은 None.
def to_safe_url(value: str | None) -> str | None:
    url = (value or "").strip()
    if not url or any(char.isspace() or char in "<>\"'" for char in url):
        return None
    if url.lower().startswith(("http://", "https://")):
        return url
    return f"https://{url}" if _BARE_DOMAIN.match(url) else None

# 작성자 이름 가리기: 김민수 -> 김**
def mask_name(name: str) -> str:
    return name[:1] + "*" * (len(name) - 1)

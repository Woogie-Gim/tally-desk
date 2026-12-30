from difflib import SequenceMatcher

from app.normalize import strip_company, unify_whitespace, unify_width


def partner_name_key(text: str) -> str:
    """거래처명 유사도 계산용 글자. 법인 표기와 공백, 기호는 이름을 가르는 근거가 아님."""
    name = strip_company(unify_whitespace(unify_width(text))).casefold()
    return "".join(char for char in name if char.isalnum())


def similarity(a: str, b: str, cutoff: float = 0.0) -> float:
    """0부터 1까지. cutoff에 못 미치는 것이 확실하면 계산을 줄이고 0을 반환."""
    if a == b:
        return 1.0
    if cutoff:
        # 겹치는 글자 수로 구한 상한. 실제 유사도는 이 값을 넘지 못함
        a_chars, b_chars = set(a), set(b)
        common = min(sum(c in b_chars for c in a), sum(c in a_chars for c in b))
        if 2 * common / (len(a) + len(b)) < cutoff:
            return 0.0
    # SequenceMatcher는 인자 순서에 따라 값이 달라 순서를 고정
    first, second = sorted((a, b))
    return SequenceMatcher(None, first, second, autojunk=False).ratio()

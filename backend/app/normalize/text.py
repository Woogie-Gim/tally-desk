import re
import unicodedata

_COMPANY = re.compile(r"\s*(?:㈜|\(\s*주\s*\)|주식회사)\s*")
# 전각과 반각 글자가 모두 들어 있는 유니코드 구간
_WIDTH = re.compile(r"[\u3000\uff00-\uffef]")
_HYPHEN = re.compile(r"\s*[-\u2010-\u2015\u2212]\s*")


def _to_standard_width(match: re.Match[str]) -> str:
    char = match[0]
    if unicodedata.decomposition(char).startswith(("<wide>", "<narrow>")):
        return unicodedata.normalize("NFKC", char)
    return char


def unify_width(text: str) -> str:
    """전각과 반각만 통일. NFKC 전체 적용은 단위 기호나 원문자까지 바꿔서 쓰지 않음."""
    if text.isascii():
        return text
    converted = _WIDTH.sub(_to_standard_width, text)
    # 맥에서 자모로 풀린 한글과 분리된 탁점을 한 글자로 합침
    return unicodedata.normalize("NFC", converted)


def unify_whitespace(text: str) -> str:
    return " ".join(text.split())


def unify_company(text: str) -> str:
    return _COMPANY.sub("(주)", text)


def strip_company(text: str) -> str:
    return _COMPANY.sub("", text)


def remove_hyphens(text: str) -> str:
    return _HYPHEN.sub("", text)


def is_dash(text: str) -> bool:
    return bool(text.strip()) and not remove_hyphens(text)

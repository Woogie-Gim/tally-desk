import re
from decimal import Decimal

_PLAIN = re.compile(r"-?[0-9]+(?:\.[0-9]+)?")
_NUMBER = r"(?:[0-9]{1,3}(?:,[0-9]{3})+|[0-9]+)(?:\.[0-9]+)?"
_WON = r"[₩￦\\]?"
_SIGNED = re.compile(rf"(?P<sign>[-+\u2212]?){_WON}(?P<sign2>[-+\u2212]?)(?P<number>{_NUMBER})원?")
_PARENTHESES = re.compile(rf"{_WON}\({_WON}(?P<number>{_NUMBER})원?\)원?")


def parse_amount(text: str, *, unify: bool = True) -> Decimal | None:
    """금액 문자열을 Decimal로 바꿈. 뜻이 분명하지 않으면 None.

    unify가 False면 쉼표나 원 표시가 없는 숫자만 받음.
    """
    if not unify:
        return Decimal(text) if _PLAIN.fullmatch(text) else None
    compact = re.sub(r"\s+", "", text)
    if match := _PARENTHESES.fullmatch(compact):
        return -Decimal(match["number"].replace(",", ""))
    match = _SIGNED.fullmatch(compact)
    if match is None or (match["sign"] and match["sign2"]):
        return None
    number = Decimal(match["number"].replace(",", ""))
    return number if (match["sign"] + match["sign2"]) in ("", "+") else -number

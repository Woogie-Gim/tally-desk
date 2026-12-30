import datetime as dt
import re

_WEEKDAY = r"(?:\s*\([월화수목금토일]\))?"
_TIME = r"(?:[ T]\s*[0-9]{1,2}:[0-9]{2}(?::[0-9]{2}(?:\.[0-9]+)?)?)?"
_PATTERNS = [
    re.compile(pattern + _WEEKDAY + _TIME)
    for pattern in (
        r"(?P<y>[0-9]{4})\s*(?P<sep>[-./])\s*(?P<m>[0-9]{1,2})\s*(?P=sep)\s*(?P<d>[0-9]{1,2})\.?",
        r"(?P<y>[0-9]{4})\s*년\s*(?P<m>[0-9]{1,2})\s*월\s*(?P<d>[0-9]{1,2})\s*일",
        r"(?P<y>(?:19|20)[0-9]{2})(?P<m>[0-9]{2})(?P<d>[0-9]{2})",
    )
]
_ISO = re.compile(r"(?P<y>[0-9]{4})-(?P<m>[0-9]{2})-(?P<d>[0-9]{2})")
_SERIAL = re.compile(r"([0-9]{5})(?:\.[0-9]+)?")

# 날짜 뒤에 의미 없이 붙은 0시 정각
_MIDNIGHT = re.compile(
    r"(?<![0-9])(?P<date>[0-9]{4}\s*[-./]\s*[0-9]{1,2}\s*[-./]\s*[0-9]{1,2}\.?"
    r"|[0-9]{4}\s*년\s*[0-9]{1,2}\s*월\s*[0-9]{1,2}\s*일|[0-9]{8})"
    + _WEEKDAY
    + r"[ T]\s*0?0:00(?::00(?:\.0+)?)?(?![0-9:.])"
)

_EPOCH_1900 = dt.date(1899, 12, 30)
_EPOCH_1904 = dt.date(1904, 1, 1)
# 2099-12-31. 다섯 자리 수가 모두 날짜로 바뀌는 것을 막음
_MAX_SERIAL_DATE = dt.date(2099, 12, 31)


def _to_date(match: re.Match[str]) -> dt.date | None:
    try:
        return dt.date(int(match["y"]), int(match["m"]), int(match["d"]))
    except ValueError:
        return None


def parse_date(text: str, *, unify: bool = True, date_1904: bool = False) -> dt.date | None:
    """날짜 문자열이나 엑셀 일련번호를 날짜로 바꿈. 확정할 수 없으면 None.

    unify가 False면 YYYY-MM-DD만 받음.
    """
    if not unify:
        match = _ISO.fullmatch(text)
        return _to_date(match) if match else None
    text = text.strip()
    for pattern in _PATTERNS:
        if match := pattern.fullmatch(text):
            return _to_date(match)
    if match := _SERIAL.fullmatch(text):
        epoch = _EPOCH_1904 if date_1904 else _EPOCH_1900
        date = epoch + dt.timedelta(days=int(match[1]))
        return date if date <= _MAX_SERIAL_DATE else None
    return None


def drop_midnight(text: str) -> str:
    """보여줄 글자에서 0시 정각이 붙은 날짜를 YYYY-MM-DD로 줄임. 실제 시각은 남김."""

    def shorten(match: re.Match[str]) -> str:
        date = parse_date(match["date"])
        return date.isoformat() if date else match[0]

    return _MIDNIGHT.sub(shorten, text)

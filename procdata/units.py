"""Read design ratings as printed on P&IDs, e.g. '570/FV psig / 610/27.1 F'."""
import re

_P = {"psig": 1.0, "barg": 14.5038, "kpag": 0.145038}
_NUM = r"(-?\d+(?:\.\d+)?)"
_RATING = re.compile(_NUM + r"(?:\s*/\s*(?:FV|" + _NUM + r"))?\s*(psig|barg|kpag)", re.I)
_TEMP = re.compile(r"(?:psig|barg|kpag)\s*/\s*" + _NUM + r"(?:\s*/\s*" + _NUM + r")?\s*°?\s*([FC])\b", re.I)
_DUTY = re.compile(_NUM + r"\s*(MMBTU/HR|KW|MW)\b", re.I)


def rating(text):
    """-> {pressure_psig, t_max_f, t_min_f, full_vacuum}; None where the text does not say."""
    text = text or ""
    out = dict(pressure_psig=None, t_max_f=None, t_min_f=None, full_vacuum="FV" in text.upper())
    m = _RATING.search(text)
    if m:
        out["pressure_psig"] = round(float(m[1]) * _P[m[3].lower()], 1)
    m = _TEMP.search(text)
    if m:
        f = (lambda v: v) if m[3].upper() == "F" else (lambda v: v * 9 / 5 + 32)
        out["t_max_f"] = round(f(float(m[1])), 1)
        out["t_min_f"] = round(f(float(m[2])), 1) if m[2] else None
    return out


def duty_kw(text):
    m = _DUTY.search(text or "")
    if not m:
        return None
    return round(float(m[1]) * {"MMBTU/HR": 293.0711, "KW": 1.0, "MW": 1000.0}[m[2].upper()], 1)

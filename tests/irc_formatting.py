import re


def strip_codes(s):
    s = re.sub(r"\x03\d{2}", "", s)
    return re.sub(r"[\x02\x0f\x1d\x1f]", "", s)

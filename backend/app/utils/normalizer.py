import re


def normalize_cn_no(code: str | None) -> str:
    if not code:
        return ""
    normalized = str(code).strip().upper()
    return re.sub(r"[\/\.\-\s_]+", "", normalized)


def normalize_do_no(code: str | None) -> str:
    if not code:
        return ""
    normalized = str(code).strip().upper()
    return re.sub(r"\s+", "", normalized)

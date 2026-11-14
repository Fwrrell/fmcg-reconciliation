import re
from datetime import date, datetime
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation

_MONTHS = {
    "JANUARI": 1,
    "FEBRUARI": 2,
    "PEBRUARI": 2,
    "MARET": 3,
    "APRIL": 4,
    "MEI": 5,
    "JUNI": 6,
    "JULI": 7,
    "AGUSTUS": 8,
    "SEPTEMBER": 9,
    "OKTOBER": 10,
    "NOVEMBER": 11,
    "DESEMBER": 12,
}


def normalize_code(code):
    # 'MT2.08/26.207' -> 'MT20826207'
    if not code:
        return ""
    return re.sub(r"[^A-Z0-9]", "", str(code).upper())


def parse_amount(value):
    # 'Rp 173.514.800,00' -> 173514800
    if value is None or isinstance(value, bool):
        return None
    if isinstance(value, (int, Decimal)):
        return int(value)
    if isinstance(value, float):
        return int(round(value))

    text = str(value).strip()
    if not text:
        return None

    negative = text.startswith("-")
    digits = re.sub(r"[^\d,.]", "", text)
    if not digits:
        return None

    if "," in digits:
        digits = digits.replace(".", "").replace(",", ".")
    else:
        digits = digits.replace(".", "")

    try:
        amount = Decimal(digits)
    except InvalidOperation:
        return None

    if negative:
        amount = -amount
    return int(amount.to_integral_value(rounding=ROUND_HALF_UP))


def parse_date(value):
    # menerima '2026-05-31' dan '31/05/2026'
    if value is None:
        return None
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value

    text = str(value).strip()
    if not text:
        return None

    for pattern in (r"^(\d{4})-(\d{2})-(\d{2})$", r"^(\d{1,2})[/-](\d{1,2})[/-](\d{4})$"):
        match = re.match(pattern, text)
        if not match:
            continue
        first, second, third = match.groups()
        try:
            if len(first) == 4:
                return date(int(first), int(second), int(third))
            return date(int(third), int(second), int(first))
        except ValueError:
            return None
    return None


def parse_period(text):
    # "Periode Mei 2026"          -> bulan 2026-05
    # "1 Januari s.d 28 Feb 2026" -> rentang 2026-01-01 .. 2026-02-28
    empty = {
        "periode_type": None,
        "periode_month": None,
        "periode_start": None,
        "periode_end": None,
    }
    if not text:
        return empty

    upper = str(text).upper()

    match = re.search(
        r"(\d{1,2})\s+([A-Z]+)\s*(?:S\.?D\.?|S/D|SAMPAI|HINGGA|-|–)\s*"
        r"(\d{1,2})\s+([A-Z]+)\s+(\d{4})",
        upper,
    )
    if match:
        start_day, start_name, end_day, end_name, year = match.groups()
        start_month = _MONTHS.get(start_name)
        end_month = _MONTHS.get(end_name)
        if start_month and end_month:
            end_year = int(year)
            start_year = end_year - 1 if start_month > end_month else end_year
            try:
                return {
                    "periode_type": "RANGE",
                    "periode_month": None,
                    "periode_start": date(start_year, start_month, int(start_day)).isoformat(),
                    "periode_end": date(end_year, end_month, int(end_day)).isoformat(),
                }
            except ValueError:
                pass

    dates = re.findall(r"\b(\d{1,2})[/-](\d{1,2})[/-](\d{4})\b", upper)
    if len(dates) >= 2:
        start = parse_date(f"{dates[0][0]}/{dates[0][1]}/{dates[0][2]}")
        end = parse_date(f"{dates[1][0]}/{dates[1][1]}/{dates[1][2]}")
        if start and end:
            return {
                "periode_type": "RANGE",
                "periode_month": None,
                "periode_start": start.isoformat(),
                "periode_end": end.isoformat(),
            }

    if len(dates) == 1:
        single = parse_date(f"{dates[0][0]}/{dates[0][1]}/{dates[0][2]}")
        if single:
            return {
                "periode_type": "MONTH",
                "periode_month": f"{single.year}-{single.month:02d}",
                "periode_start": None,
                "periode_end": None,
            }

    for name, month in _MONTHS.items():
        match = re.search(rf"{name}\s+(\d{{4}})", upper)
        if match:
            return {
                "periode_type": "MONTH",
                "periode_month": f"{match.group(1)}-{month:02d}",
                "periode_start": None,
                "periode_end": None,
            }

    match = re.search(r"(\d{4})-(\d{2})", upper)
    if match:
        return {
            "periode_type": "MONTH",
            "periode_month": f"{match.group(1)}-{match.group(2)}",
            "periode_start": None,
            "periode_end": None,
        }

    return empty

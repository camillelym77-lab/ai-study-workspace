import re
from datetime import date, timedelta
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError


MONTHS = {name.lower(): index for index, name in enumerate(
    "January February March April May June July August September October November December".split(), 1)}
MONTH = "|".join(MONTHS)
WEEKDAYS = "Monday Tuesday Wednesday Thursday Friday Saturday Sunday".lower().split()
NUMERAL = dict(zip("一二三四五六七八九十", range(1, 11))) | {"两": 2, "半": .5}
DATE = re.compile(
    rf"(?P<iso>(?<!\d)\d{{4}}[-/.]\d{{1,2}}[-/.]\d{{1,2}}(?!\d))"
    rf"|(?P<chinese>(?:\d{{4}}年)?\d{{1,2}}月\d{{1,2}}[日号]?)"
    rf"|(?P<english>\b(?:(?:{MONTH})\s+\d{{1,2}}(?:st|nd|rd|th)?(?:,?\s+\d{{4}})?"
    rf"|\d{{1,2}}(?:st|nd|rd|th)?\s+(?:{MONTH})(?:\s+\d{{4}})?)\b)"
    r"|(?P<relative>\b(?:today|tomorrow|in\s+\d{1,3}\s+days?|next\s+(?:"
    + "|".join(WEEKDAYS)
    + r"))\b|今天|明天|后天|\d{1,3}天后|下(?:周|星期)[一二三四五六日天])"
    r"|(?P<ambiguous>(?<!\d)\d{1,2}/\d{1,2}(?:/\d{2,4})?(?!\d))",
    re.I,
)
CUE = re.compile(
    r"(?P<exam_date>\b(?:exam|assessment|test)(?:\s+date)?\b|考试|测验日期)"
    r"|(?P<start>\b(?:start|starting|begin|beginning|from)\b|开始|起始|从)"
    r"|(?P<deadline>\b(?:deadline|due|by|before)\b|截止|到期|前完成|前交|之前)",
    re.I,
)
DAILY = re.compile(r"\b(?:daily|(?:per|a|each|every)\s+day)\b|每天|每日|每晚|日均", re.I)
DURATION = re.compile(
    r"(?P<hours>\d+(?:\.\d+)?|[一二两三四五六七八九十半])\s*"
    r"(?:(?:个)?半\s*小时|(?:个)?\s*小时|hours?\b|hrs?\b|h(?=\s|\d|$))"
    r"(?:\s*(?:and\s*)?(?P<extra>\d{1,3})\s*(?:minutes?\b|mins?\b|m\b|分钟))?"
    r"|(?P<minutes>\d{1,3})\s*(?:minutes?\b|mins?\b|m\b|分钟)",
    re.I,
)
TIMEZONE = re.compile(r"(?<![\w/])(?:[A-Za-z_]+(?:/[A-Za-z_+-]+)+|UTC(?:\s*[+-]\d{1,2}(?::\d{2})?)?|GMT(?:\s*[+-]\d{1,2}(?::\d{2})?)?)(?![\w/])|北京时间", re.I)
CLAUSE = re.compile(r"[。！？；;\n]|(?<!\d),(?!\s*\d{4}\b)|[，]|(?<=\w)\.(?!\d)")
PRIORITY = re.compile(r"\b(?:prioriti[sz]e|focus on|priority\s*:)\s*([^。！？；;,，\n.]+)|"
                      r"(?:优先(?:复习|学习)?|重点复习)\s*([^。！？；;,，\n.]+)", re.I)


def explicit_priorities(text):
    priorities = []
    for match in PRIORITY.finditer(text):
        value = next(group.strip() for group in match.groups() if group)
        if value and value not in [item["value"] for item in priorities]:
            priorities.append({"value": value[:120], "source": "explicit", "evidence": match[0][:150]})
    return priorities[:3]


def timezone_name(value):
    value = value.strip()
    if value == "北京时间":
        return "Asia/Shanghai"
    fixed = re.fullmatch(r"(?:UTC|GMT)\s*(?:([+-])(\d{1,2})(?::(\d{2}))?)?", value, re.I)
    if fixed:
        sign, hours, minutes = fixed.groups()
        if not sign:
            return "UTC"
        hours, minutes = int(hours), int(minutes or 0)
        if hours <= 14 and minutes < 60 and (hours < 14 or minutes == 0):
            return f"UTC{sign}{hours:02}:{minutes:02}"
        return None
    try:
        return ZoneInfo(value).key
    except (ZoneInfoNotFoundError, ValueError):
        return None


def match_date(match, reference):
    raw = match[0].lower()
    kind = match.lastgroup
    if kind == "ambiguous":
        raise ValueError("Use YYYY-MM-DD for numeric dates.")
    if kind == "relative":
        simple = {"today": 0, "tomorrow": 1, "今天": 0, "明天": 1, "后天": 2}
        if raw in simple:
            return reference + timedelta(days=simple[raw])
        if raw.startswith(("next ", "下周", "下星期")):
            chinese_days = dict(zip("一二三四五六日", range(7))) | {"天": 6}
            day = WEEKDAYS.index(raw.split()[-1]) if raw.startswith("next ") else chinese_days[raw[-1]]
            return reference + timedelta(days=7 - reference.weekday() + day)
        return reference + timedelta(days=int(re.search(r"\d+", raw)[0]))
    numbers = list(map(int, re.findall(r"\d+", raw)))
    if kind == "english":
        month = MONTHS[re.search(MONTH, raw)[0]]
        day, *year = numbers
    else:
        *year, month, day = numbers
    candidate = date(year[0] if year else reference.year, month, day)
    if not year and candidate < reference:
        candidate = date(reference.year + 1, month, day)
    return candidate


def role_for_date(before, after):
    previous = list(CUE.finditer(before))
    following = CUE.search(after)
    if following and not after[:following.start()].strip(" \t:-") and (
            not previous or not previous[-1][0].isascii() and previous[-1].end() != len(before.rstrip())):
        return following.lastgroup
    return previous[-1].lastgroup if previous else "deadline" if re.match(r"\s*(?:前|之前)", after) else None


def extract(text, reference, browser_timezone=None):
    values = {}
    conflicts = []
    date_candidates = {}
    for raw_clause in CLAUSE.split(text):
        matches = list(DATE.finditer(raw_clause))
        prior_role = None
        for index, match in enumerate(matches):
            before = raw_clause[matches[index - 1].end() if index else 0:match.start()]
            after = raw_clause[match.end():matches[index + 1].start() if index + 1 < len(matches) else len(raw_clause)]
            role = role_for_date(before, after)
            if not role and re.fullmatch(r"\s*(?:or|and|或者|或|和|、)\s*", before, re.I):
                role = prior_role
            if not role:
                continue
            prior_role = role
            try:
                value = match_date(match, reference)
            except ValueError:
                conflicts.append(f"Confirm the {role.replace('_', ' ')} written as {match[0]}.")
                date_candidates.setdefault(role, []).append(None)
                continue
            source = "explicit" if re.search(r"\d{4}", match[0]) else "resolved"
            date_candidates.setdefault(role, []).append((value, source, match[0]))
    for role, candidates in date_candidates.items():
        if None in candidates or len({item[0] for item in candidates}) != 1:
            if len(candidates) > 1:
                conflicts.append(f"More than one {role.replace('_', ' ')} was supplied. Choose one.")
            continue
        value, source, evidence = candidates[0]
        values[role] = {"value": value.isoformat(), "source": source, "evidence": evidence}

    budgets = {}
    for clause in CLAUSE.split(text):
        if not DAILY.search(clause):
            continue
        for match in DURATION.finditer(clause):
            if match["minutes"]:
                minutes = int(match["minutes"])
            else:
                raw = match["hours"]
                hours = NUMERAL[raw] if raw in NUMERAL else float(raw)
                extra = 30 if "半" in match[0] and raw != "半" else int(match["extra"] or 0)
                minutes = round(hours * 60 + extra)
            budgets[minutes] = match[0]
    if len(budgets) > 1:
        conflicts.append("More than one daily time budget was supplied. Choose one.")
    elif budgets:
        minutes, evidence = next(iter(budgets.items()))
        if 5 <= minutes <= 720:
            values["minutes_per_day"] = {"value": minutes, "source": "explicit", "evidence": evidence}
        else:
            conflicts.append("Daily study time must be between 5 and 720 minutes.")

    zones = {tz: match[0] for match in TIMEZONE.finditer(text) if (tz := timezone_name(match[0]))}
    if len(zones) == 1:
        zone, evidence = next(iter(zones.items()))
        values["timezone"] = {"value": zone, "source": "explicit", "evidence": evidence}
    elif len(zones) > 1:
        conflicts.append("More than one timezone was supplied. Choose one.")
    elif browser_timezone and (zone := timezone_name(browser_timezone)):
        values["timezone"] = {"value": zone, "source": "browser", "evidence": None}

    def value(name):
        return values.get(name, {}).get("value")

    start, exam, due = value("start") or reference.isoformat(), value("exam_date"), value("deadline")
    if exam and due and due > exam:
        conflicts.append("The task deadline is after the exam. Confirm the date to plan against.")
    if due is None and "deadline" not in date_candidates and exam:
        due = exam
        values["deadline"] = {**values["exam_date"], "source": "derived_from_exam"}
    if due and not 1 <= (date.fromisoformat(due) - date.fromisoformat(start)).days <= 31:
        conflicts.append("Choose a deadline 1 to 31 days after the study start.")
    missing = [label for name, label in (("deadline", "deadline"), ("minutes_per_day", "daily time budget"))
               if not value(name)]
    return {"fields": values, "conflicts": conflicts, "missing": missing,
            **{name: value(name) for name in ("start", "exam_date", "deadline", "minutes_per_day", "timezone")}}

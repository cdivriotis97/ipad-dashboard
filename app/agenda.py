"""Parse what the iPhone sends and turn it into display-ready data.

One item per line, title last so that it may contain "|":
  events:    start|end|all_day|calendar|title
  reminders: due|list|title        (due may be empty)
Dates are ISO 8601.
"""
from datetime import datetime, time, timedelta
from zlib import crc32

DAYS = ["Lundi", "Mardi", "Mercredi", "Jeudi", "Vendredi", "Samedi", "Dimanche"]
MONTHS = ["janvier", "février", "mars", "avril", "mai", "juin", "juillet",
          "août", "septembre", "octobre", "novembre", "décembre"]
TRUE_WORDS = {"1", "true", "yes", "oui"}
FALSE_WORDS = {"", "0", "false", "no", "non"}
SHORT_MONTHS = ["janv.", "févr.", "mars", "avr.", "mai", "juin", "juil.",
                "août", "sept.", "oct.", "nov.", "déc."]
MAX_ITEMS = 500
MAX_TEXT = 200
COLORS = 6


def _date(text, tz):
    value = datetime.fromisoformat(text.strip())
    return value.replace(tzinfo=tz) if value.tzinfo is None else value.astimezone(tz)


def _parse(text, parse_line):
    items, rejected = [], 0
    for line in text.splitlines():
        if not line.strip():
            continue
        try:
            if len(items) >= MAX_ITEMS:
                raise ValueError("too many items")
            items.append(parse_line(line))
        except (ValueError, OverflowError):
            rejected += 1
    return items, rejected


def parse_events(text, tz):
    def parse_line(line):
        start, end, all_day, calendar, title = line.split("|", 4)
        flag = all_day.strip().lower()
        if flag not in TRUE_WORDS | FALSE_WORDS:
            raise ValueError("bad all-day flag")
        start, end = _date(start, tz), _date(end, tz)
        if end < start:
            raise ValueError("event ends before it starts")
        return {
            "start": start.isoformat(),
            "end": end.isoformat(),
            "all_day": flag in TRUE_WORDS,
            "calendar": calendar.strip()[:MAX_TEXT],
            "title": title.strip()[:MAX_TEXT] or "(sans titre)",
        }
    return _parse(text, parse_line)


def parse_reminders(text, tz):
    def parse_line(line):
        due, name, title = line.split("|", 2)
        if not title.strip():
            raise ValueError("empty title")
        return {
            "due": _date(due, tz).isoformat() if due.strip() else None,
            "list": name.strip()[:MAX_TEXT],
            "title": title.strip()[:MAX_TEXT],
        }
    return _parse(text, parse_line)


def day_label(day, today):
    if day == today:
        return "Aujourd'hui"
    if day == today + timedelta(days=1):
        return "Demain"
    return f"{DAYS[day.weekday()]} {day.day} {MONTHS[day.month - 1]}"


def long_date(day):
    return f"{DAYS[day.weekday()]} {day.day} {MONTHS[day.month - 1]}"


def build_days(events, now, count=7):
    """Group events by day, for today and the following days."""
    today, tz = now.date(), now.tzinfo
    days = []
    for offset in range(count):
        day = today + timedelta(days=offset)
        rows = []
        for event in events:
            start, end = _date(event["start"], tz), _date(event["end"], tz)
            last = end.date()
            # An event that ends at midnight does not occupy the next day.
            if end > start and end.time() == time(0):
                last -= timedelta(days=1)
            if not start.date() <= day <= last:
                continue
            if not event["all_day"] and start < end <= now:
                continue
            if event["all_day"]:
                label, order = "Journée", ""
            elif start.date() < day:
                label, order = "Suite", ""
            else:
                label = order = start.strftime("%H:%M")
            rows.append({
                "time": label,
                "title": event["title"],
                "color": crc32(event["calendar"].encode()) % COLORS,
                "_order": (order, event["title"]),
            })
        rows.sort(key=lambda row: row.pop("_order"))
        if rows or offset == 0:
            days.append({"label": day_label(day, today), "events": rows})
    return days


def build_reminders(reminders, now):
    """Overdue first, then by due date, undated last."""
    rows = []
    for item in reminders:
        due = _date(item["due"], now.tzinfo) if item["due"] else None
        label = ""
        if due:
            day, today = due.date(), now.date()
            if today <= day <= today + timedelta(days=1):
                label = day_label(day, today)
            else:
                label = f"{day.day} {SHORT_MONTHS[day.month - 1]}"
            if due.time() != time(0):
                label += due.strftime(" %H:%M")
        rows.append((due is None, due.timestamp() if due else 0, item["title"], {
            "title": item["title"],
            "list": item.get("list", ""),
            "due": label,
            "late": bool(due and due < now and not (
                due.time() == time(0) and due.date() == now.date())),
        }))
    rows.sort(key=lambda row: row[:3])
    return [row[3] for row in rows]

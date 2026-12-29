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
# The only reminder list on screen, compared without case, spaces or symbols.
REMINDER_LIST = "todo"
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


def visible_reminders(reminders):
    def key(name):
        return "".join(char for char in name.lower() if char.isalnum())
    return [item for item in reminders if key(item["list"]) == REMINDER_LIST]


def _entries(events, reminders, now):
    """Events and dated reminders in one shape, with their first and last day."""
    tz = now.tzinfo
    for event in events:
        start, end = _date(event["start"], tz), _date(event["end"], tz)
        last = end.date()
        # An event that ends at midnight does not occupy the next day.
        if end > start and end.time() == time(0):
            last -= timedelta(days=1)
        yield {
            "first": start.date(),
            "last": last,
            # Bars are drawn across the days, like on the iPhone.
            "bar": event["all_day"] or last > start.date(),
            "time": "" if event["all_day"] else start.strftime("%H:%M"),
            "title": event["title"],
            "color": crc32(event["calendar"].encode()) % COLORS,
            "kind": "event",
        }
    for item in reminders:
        if not item["due"]:
            continue
        due = _date(item["due"], tz)
        yield {
            "first": due.date(),
            "last": due.date(),
            "bar": False,
            "time": "" if due.time() == time(0) else due.strftime("%H:%M"),
            "title": item["title"],
            "color": 0,
            "kind": "reminder",
        }


def _week_bars(entries, monday):
    """Place the bars of a week on lanes so that they never overlap."""
    bars, lanes = [], []
    for entry in entries:
        start = max((entry["first"] - monday).days, 0)
        end = min((entry["last"] - monday).days, 6)
        if not entry["bar"] or start > end:
            continue
        lane = next((i for i, busy in enumerate(lanes) if busy < start), len(lanes))
        if lane == len(lanes):
            lanes.append(end)
        else:
            lanes[lane] = end
        bars.append({"title": entry["title"], "color": entry["color"],
                     "start": start, "span": end - start + 1, "lane": lane})
    return bars


def build_calendar(events, reminders, now, count=2):
    """Whole weeks from Monday, starting with the current one."""
    today = now.date()
    first = today - timedelta(days=today.weekday())
    entries = sorted(_entries(events, reminders, now), key=lambda entry: (
        not entry["bar"], entry["first"], -entry["last"].toordinal(),
        entry["time"], entry["title"]))
    weeks = []
    for index in range(count):
        monday = first + timedelta(weeks=index)
        days = []
        for offset in range(7):
            day = monday + timedelta(days=offset)
            items = [{key: entry[key] for key in ("time", "title", "color", "kind", "bar")}
                     for entry in entries if entry["first"] <= day <= entry["last"]]
            number = str(day.day)
            if day.day == 1:
                number += f" {SHORT_MONTHS[day.month - 1]}"
            days.append({"number": number, "label": day_label(day, today),
                         "today": day == today, "past": day < today, "items": items})
        weeks.append({"days": days, "bars": _week_bars(entries, monday)})
    end = first + timedelta(weeks=count, days=-1)
    title = MONTHS[first.month - 1].capitalize()
    if end.month != first.month:
        title += f" – {MONTHS[end.month - 1]}"
    return {"title": title, "weeks": weeks}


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

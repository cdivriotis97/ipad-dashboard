"""Weather and server status."""
import json
import logging
import threading
import time
import urllib.parse
import urllib.request

import psutil

WEATHER_URL = "https://api.open-meteo.com/v1/forecast"
REFRESH_SECONDS = 15 * 60
RETRY_SECONDS = 2 * 60
SHORT_DAYS = ["Lun", "Mar", "Mer", "Jeu", "Ven", "Sam", "Dim"]


def describe(code):
    """Map a WMO weather code to an icon iOS 9 can draw and a French label."""
    if code == 0:
        return "☀️", "Ciel dégagé"
    if code <= 2:
        return "⛅️", "Éclaircies"
    if code == 3:
        return "☁️", "Couvert"
    if code in (45, 48):
        return "☁️", "Brouillard"
    if code in (71, 73, 75, 77, 85, 86):
        return "❄️", "Neige"
    if code >= 95:
        return "⚡️", "Orage"
    if code in (51, 53, 55, 56, 57):
        return "☔️", "Bruine"
    return "☔️", "Pluie"


class Weather:
    def __init__(self, latitude, longitude, timezone, label):
        self._label = label
        self._url = WEATHER_URL + "?" + urllib.parse.urlencode({
            "latitude": latitude,
            "longitude": longitude,
            "timezone": str(timezone),
            "current": "temperature_2m,weather_code",
            "daily": "weather_code,temperature_2m_max,temperature_2m_min,"
                     "precipitation_probability_max",
            "forecast_days": 4,
        })
        self._lock = threading.Lock()
        self._next = 0.0
        self._value = None

    def get(self):
        # Only one thread refreshes; the others keep the previous value.
        if time.monotonic() >= self._next and self._lock.acquire(blocking=False):
            try:
                self._value = self._fetch()
                self._next = time.monotonic() + REFRESH_SECONDS
            except (OSError, ValueError, KeyError, TypeError, IndexError) as error:
                logging.warning("weather refresh failed: %s", error)
                self._next = time.monotonic() + RETRY_SECONDS
            finally:
                self._lock.release()
        return self._value

    def _fetch(self):
        with urllib.request.urlopen(self._url, timeout=5) as response:
            return self._format(json.load(response))

    def _format(self, raw):
        icon, text = describe(raw["current"]["weather_code"])
        daily, days = raw["daily"], []
        for index, day in enumerate(daily["time"]):
            weekday = time.strptime(day, "%Y-%m-%d").tm_wday
            days.append({
                "label": "Auj." if index == 0 else SHORT_DAYS[weekday],
                "icon": describe(daily["weather_code"][index])[0],
                "max": round(daily["temperature_2m_max"][index]),
                "min": round(daily["temperature_2m_min"][index]),
                "rain": daily["precipitation_probability_max"][index],
            })
        return {
            "place": self._label,
            "temperature": round(raw["current"]["temperature_2m"]),
            "icon": icon,
            "text": text,
            "days": days,
        }


def server_status(path):
    """/proc is not namespaced for these values, so they describe the VPS."""
    uptime = int(time.time() - psutil.boot_time())
    return {
        "cpu": round(psutil.cpu_percent(interval=None)),
        "memory": round(psutil.virtual_memory().percent),
        "disk": round(psutil.disk_usage(path).percent),
        "uptime": f"{uptime // 86400} j {uptime % 86400 // 3600} h",
    }

"""YouTube scheduled publishing: har video ko agle khali IST time par public karta hai.

YT_SCHEDULE_TIMES="09:00,19:00" (IST) set ho to schedule hota hai, khali ho to purana tarika.
Bhare hue time yt_slots/ folder me khali files ke roop me rehte hain (workflow inhe commit karta hai).
"""
import os
from datetime import datetime, timedelta, timezone
from pathlib import Path

IST = timezone(timedelta(hours=5, minutes=30))
SLOT_DIR = Path("yt_slots")
MIN_LEAD = timedelta(minutes=15)  # upload aur publish ke beech kam se kam itna gap
STAMP = "%Y%m%dT%H%MZ"


def next_slot(queue="long", now=None):
    """Agla khali publish time (IST datetime) ya None (scheduling band)."""
    times = []
    for part in os.environ.get("YT_SCHEDULE_TIMES", "").split(","):
        try:
            t = datetime.strptime(part.strip(), "%H:%M")
            times.append((t.hour, t.minute))
        except ValueError:
            if part.strip():
                print(f"⚠️ Galat schedule time ignore kiya: {part!r}")
    if not times:
        return None
    now = (now or datetime.now(IST)).astimezone(IST)
    day = now.replace(hour=0, minute=0, second=0, microsecond=0)
    while True:
        for hour, minute in sorted(times):
            slot = day.replace(hour=hour, minute=minute)
            if slot >= now + MIN_LEAD and not (SLOT_DIR / _name(queue, slot)).exists():
                return slot
        day += timedelta(days=1)


def _name(queue, slot):
    return f"{queue}_{slot.astimezone(timezone.utc).strftime(STAMP)}"


def rfc3339(slot):
    return slot.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def label(slot):
    return slot.strftime("%d %b, %I:%M %p IST")


def mark_used(queue, slot, now=None):
    """Upload safal hone par time ko bhara hua likho, aur beete hue time hata do."""
    now = (now or datetime.now(IST)).astimezone(timezone.utc)
    SLOT_DIR.mkdir(exist_ok=True)
    for f in SLOT_DIR.iterdir():
        if f.name.rsplit("_", 1)[-1] < now.strftime(STAMP):
            f.unlink()
    (SLOT_DIR / _name(queue, slot)).touch()

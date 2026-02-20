from datetime import datetime, date, time, timedelta

SERVICES = {
    "1": ("Haircut", 30),
    "2": ("Beard Trim", 15),
    "3": ("Haircut + Wash", 45),
}

# Simple shop hours (change later)
OPEN_HOUR = 10
CLOSE_HOUR = 20  # last slot starts before this

SLOT_MINUTES = 30  # appointment grid

def normalize_text(s: str) -> str:
    return (s or "").strip().lower()

def parse_date_yyyy_mm_dd(text: str) -> date | None:
    try:
        return datetime.strptime(text.strip(), "%Y-%m-%d").date()
    except Exception:
        return None

def parse_time_hh_mm(text: str) -> time | None:
    try:
        return datetime.strptime(text.strip(), "%H:%M").time()
    except Exception:
        return None

def generate_slots(for_date: date) -> list[str]:
    # returns ["10:00", "10:30", ...]
    start = datetime.combine(for_date, time(OPEN_HOUR, 0))
    end = datetime.combine(for_date, time(CLOSE_HOUR, 0))
    slots = []
    cur = start
    while cur < end:
        slots.append(cur.strftime("%H:%M"))
        cur += timedelta(minutes=SLOT_MINUTES)
    return slots

def format_services_menu() -> str:
    return (
        "Choose a service:\n"
        "1) Haircut\n"
        "2) Beard Trim\n"
        "3) Haircut + Wash\n\n"
        "Reply with 1 / 2 / 3"
    )

def format_slots(slots: list[str]) -> str:
    # Show first 8 slots to keep WhatsApp message small
    shown = slots[:8]
    lines = "\n".join([f"- {s}" for s in shown])
    extra = "" if len(slots) <= 8 else f"\n(+{len(slots)-8} more…)"
    return f"Available time slots:\n{lines}{extra}\n\nReply with time like 11:30"

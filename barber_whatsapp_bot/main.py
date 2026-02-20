import os
from importlib import import_module
from xml.sax.saxutils import escape
from datetime import datetime
from fastapi import FastAPI, Depends, Form
from fastapi.responses import Response
from dotenv import load_dotenv
from sqlalchemy.orm import Session

from db import Base, engine, get_db
from models import ConversationState, Appointment
from booking import (
    SERVICES,
    normalize_text,
    parse_date_yyyy_mm_dd,
    parse_time_hh_mm,
    generate_slots,
    format_services_menu,
    format_slots,
)

load_dotenv()

app = FastAPI(title="Barber WhatsApp Bot (Twilio)")

# Create tables
Base.metadata.create_all(bind=engine)

SHOP_NAME = os.getenv("SHOP_NAME", "Barber Shop")


@app.get("/")
def root():
    return {
        "message": f"{SHOP_NAME} WhatsApp bot is running",
        "docs": "/docs",
        "webhook": "/webhook/whatsapp",
    }

def twiml_message(text: str) -> Response:
    try:
        twilio_module = import_module("twilio.twiml.messaging_response")
        messaging_response_cls = getattr(twilio_module, "MessagingResponse")
        resp = messaging_response_cls()
        resp.message(text)
        return Response(content=str(resp), media_type="application/xml")
    except Exception:
        xml_text = f"<Response><Message>{escape(text)}</Message></Response>"
        return Response(content=xml_text, media_type="application/xml")

def get_or_create_state(db: Session, phone: str) -> ConversationState:
    state = db.query(ConversationState).filter(ConversationState.phone == phone).first()
    if not state:
        state = ConversationState(phone=phone, step="START")
        db.add(state)
        db.commit()
        db.refresh(state)
    return state

def reset_state(state: ConversationState):
    state.step = "START"
    state.service = None
    state.date_str = None
    state.time_str = None

def is_slot_taken(db: Session, phone: str, service: str, d, t) -> bool:
    # for MVP: prevent same date+time for ANY phone (single-chair shop)
    existing = (
        db.query(Appointment)
        .filter(Appointment.date == d)
        .filter(Appointment.time == t)
        .filter(Appointment.status == "CONFIRMED")
        .first()
    )
    return existing is not None

def cancel_latest_booking(db: Session, phone: str) -> bool:
    appt = (
        db.query(Appointment)
        .filter(Appointment.phone == phone)
        .filter(Appointment.status == "CONFIRMED")
        .order_by(Appointment.created_at.desc())
        .first()
    )
    if not appt:
        return False
    appt.status = "CANCELLED"
    db.commit()
    return True

@app.post("/webhook/whatsapp")
def whatsapp_webhook(
    From: str = Form(...),     # e.g. "whatsapp:+6591234567"
    Body: str = Form(""),
    db: Session = Depends(get_db),
):
    phone = From.strip()
    text = Body.strip()

    lower = normalize_text(text)

    # quick commands
    if lower in {"help", "menu"}:
        return twiml_message(
            f"{SHOP_NAME} booking bot commands:\n"
            "- book (start booking)\n"
            "- cancel (cancel latest booking)\n"
            "- menu/help\n"
            "\nTo book: type 'book'"
        )

    if lower == "cancel":
        ok = cancel_latest_booking(db, phone)
        return twiml_message("✅ Your latest booking was cancelled." if ok else "No active booking found to cancel.")

    state = get_or_create_state(db, phone)

    # Start / restart
    if state.step == "START":
        if lower in {"hi", "hello", "book", "booking", "start"} or lower == "":
            state.step = "SERVICE"
            db.commit()
            return twiml_message(f"👋 Welcome to {SHOP_NAME}!\n\n{format_services_menu()}")
        else:
            return twiml_message("Type 'book' to start booking, or 'help'.")

    # Step: choose service
    if state.step == "SERVICE":
        if lower in SERVICES:
            service_name, _duration = SERVICES[lower]
            state.service = service_name
            state.step = "DATE"
            db.commit()
            return twiml_message(
                f"✅ Service selected: {service_name}\n\n"
                "Now choose a date.\n"
                "Reply in format: YYYY-MM-DD (example: 2026-02-25)"
            )
        return twiml_message("Please reply with 1 / 2 / 3.\n\n" + format_services_menu())

    # Step: choose date
    if state.step == "DATE":
        d = parse_date_yyyy_mm_dd(text)
        if not d:
            return twiml_message("❌ Date format should be YYYY-MM-DD (example: 2026-02-25). Try again.")
        # basic rule: no past dates
        today = datetime.now().date()
        if d < today:
            return twiml_message("❌ That date is in the past. Please choose a future date (YYYY-MM-DD).")

        state.date_str = d.strftime("%Y-%m-%d")
        state.step = "TIME"
        db.commit()

        slots = generate_slots(d)
        return twiml_message(f"✅ Date selected: {state.date_str}\n\n{format_slots(slots)}")

    # Step: choose time
    if state.step == "TIME":
        t = parse_time_hh_mm(text)
        if not t:
            return twiml_message("❌ Time format should be HH:MM (example: 11:30). Try again.")

        d = parse_date_yyyy_mm_dd(state.date_str or "")
        if not d:
            reset_state(state)
            db.commit()
            return twiml_message("Something went wrong. Type 'book' to start again.")

        # Validate time is within allowed slots
        slot_list = generate_slots(d)
        t_str = t.strftime("%H:%M")
        if t_str not in slot_list:
            return twiml_message("❌ That time is not in the available slots.\n\n" + format_slots(slot_list))

        # Check collision (single-chair)
        if is_slot_taken(db, phone, state.service or "", d, t):
            return twiml_message("⚠️ That slot is already taken. Please pick another time.\n\n" + format_slots(slot_list))

        state.time_str = t_str
        state.step = "CONFIRM"
        db.commit()

        return twiml_message(
            "Please confirm:\n"
            f"Service: {state.service}\n"
            f"Date: {state.date_str}\n"
            f"Time: {state.time_str}\n\n"
            "Reply YES to confirm or NO to restart."
        )

    # Step: confirm
    if state.step == "CONFIRM":
        if lower in {"yes", "y", "confirm"}:
            d = parse_date_yyyy_mm_dd(state.date_str or "")
            t = parse_time_hh_mm(state.time_str or "")
            if not d or not t or not state.service:
                reset_state(state)
                db.commit()
                return twiml_message("Something went wrong. Type 'book' to start again.")

            # Final collision check
            if is_slot_taken(db, phone, state.service, d, t):
                state.step = "TIME"
                db.commit()
                return twiml_message("⚠️ That slot just got taken. Please choose another time.\n\n" + format_slots(generate_slots(d)))

            appt = Appointment(phone=phone, service=state.service, date=d, time=t, status="CONFIRMED")
            db.add(appt)

            reset_state(state)
            db.commit()

            return twiml_message(
                "✅ Booking confirmed!\n"
                f"{appt.service}\n"
                f"{appt.date.strftime('%Y-%m-%d')} at {appt.time.strftime('%H:%M')}\n\n"
                "Type 'cancel' to cancel your latest booking."
            )

        if lower in {"no", "n", "restart"}:
            reset_state(state)
            state.step = "SERVICE"
            db.commit()
            return twiml_message("No problem — let’s start again.\n\n" + format_services_menu())

        return twiml_message("Reply YES to confirm or NO to restart.")

    # fallback
    reset_state(state)
    db.commit()
    return twiml_message("Type 'book' to start booking, or 'help'.")

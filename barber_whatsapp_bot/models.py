import datetime as dt
from sqlalchemy import Date, DateTime, Integer, String, Time, func
from sqlalchemy.orm import Mapped, mapped_column
from db import Base

class ConversationState(Base):
    __tablename__ = "conversation_states"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    phone: Mapped[str] = mapped_column(String, unique=True, index=True, nullable=False)
    step: Mapped[str] = mapped_column(String, nullable=False, default="START")  # START, SERVICE, DATE, TIME, CONFIRM
    service: Mapped[str | None] = mapped_column(String, nullable=True)
    date_str: Mapped[str | None] = mapped_column(String, nullable=True)  # store YYYY-MM-DD as string
    time_str: Mapped[str | None] = mapped_column(String, nullable=True)  # store HH:MM as string
    updated_at: Mapped[dt.datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())


class Appointment(Base):
    __tablename__ = "appointments"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    phone: Mapped[str] = mapped_column(String, index=True, nullable=False)
    customer_name: Mapped[str | None] = mapped_column(String, nullable=True)
    service: Mapped[str] = mapped_column(String, nullable=False)
    date: Mapped[dt.date] = mapped_column(Date, nullable=False)
    time: Mapped[dt.time] = mapped_column(Time, nullable=False)
    status: Mapped[str] = mapped_column(String, nullable=False, default="CONFIRMED")  # CONFIRMED, CANCELLED
    created_at: Mapped[dt.datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

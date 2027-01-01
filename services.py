from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo
import os
from sqlalchemy import select
from sqlalchemy.orm import Session
from sqlalchemy.exc import IntegrityError
from .models import Appointment, Doctor, Patient, WorkingHour

class BookingError(Exception):
    def __init__(self, message: str, status_code: int = 400):
        self.message = message
        self.status_code = status_code

CLINIC_TZ = ZoneInfo(os.getenv("CLINIC_TIMEZONE", "Africa/Nairobi"))

def _clinic_now() -> datetime:
    return datetime.now(CLINIC_TZ).replace(tzinfo=None)

def normalize_local(value: datetime) -> datetime:
    if value.tzinfo is not None:
        # Convert an offset-aware request to the configured host's local timezone.
        value = value.astimezone(CLINIC_TZ).replace(tzinfo=None)
    return value.replace(second=0, microsecond=0)

def validate_slot(db: Session, doctor_id: int, starts_at: datetime, exclude_id: int | None = None):
    doctor = db.get(Doctor, doctor_id)
    if not doctor:
        raise BookingError("Doctor not found.", 404)
    if starts_at < _clinic_now():
        raise BookingError("Appointments cannot be booked in the past.")
    if starts_at.minute not in (0, 30) or starts_at.second or starts_at.microsecond:
        raise BookingError("Appointment must start on a 30-minute boundary (e.g. 09:00 or 09:30).")
    hours = db.scalar(select(WorkingHour).where(
        WorkingHour.doctor_id == doctor_id, WorkingHour.weekday == starts_at.weekday()))
    if not hours:
        raise BookingError("This doctor is not scheduled to work on the selected day.")
    end = (datetime.combine(starts_at.date(), starts_at.time()) + timedelta(minutes=30)).time()
    if starts_at.time() < hours.start_time or end > hours.end_time:
        raise BookingError("Selected slot is outside the doctor's working hours.")
    existing = select(Appointment).where(
        Appointment.doctor_id == doctor_id,
        Appointment.starts_at == starts_at,
        Appointment.status == "booked")
    if exclude_id is not None:
        existing = existing.where(Appointment.id != exclude_id)
    if db.scalar(existing):
        raise BookingError("This appointment slot is already booked.", 409)
    return doctor

def book(db: Session, doctor_id: int, patient_id: int, starts_at: datetime) -> Appointment:
    if not db.get(Patient, patient_id):
        raise BookingError("Patient not found.", 404)
    starts_at = normalize_local(starts_at)
    validate_slot(db, doctor_id, starts_at)
    appointment = Appointment(doctor_id=doctor_id, patient_id=patient_id, starts_at=starts_at, status="booked")
    db.add(appointment)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise BookingError("This appointment slot was just booked by another patient.", 409)
    db.refresh(appointment)
    return appointment

def cancel(db: Session, appointment_id: int, reason: str) -> Appointment:
    appointment = db.get(Appointment, appointment_id)
    if not appointment:
        raise BookingError("Appointment not found.", 404)
    if appointment.status == "cancelled":
        raise BookingError("Appointment has already been cancelled.", 409)
    appointment.status = "cancelled"
    appointment.cancellation_reason = reason.strip()
    db.commit()
    db.refresh(appointment)
    return appointment

def reschedule(db: Session, appointment_id: int, starts_at: datetime) -> Appointment:
    appointment = db.get(Appointment, appointment_id)
    if not appointment:
        raise BookingError("Appointment not found.", 404)
    if appointment.status == "cancelled":
        raise BookingError("A cancelled appointment cannot be rescheduled.", 409)
    starts_at = normalize_local(starts_at)
    validate_slot(db, appointment.doctor_id, starts_at, exclude_id=appointment.id)
    appointment.starts_at = starts_at
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise BookingError("This appointment slot was just booked by another patient.", 409)
    db.refresh(appointment)
    return appointment

def available_slots(db: Session, doctor_id: int, selected_date: date) -> list[datetime]:
    doctor = db.get(Doctor, doctor_id)
    if not doctor:
        raise BookingError("Doctor not found.", 404)
    hours = db.scalar(select(WorkingHour).where(
        WorkingHour.doctor_id == doctor_id, WorkingHour.weekday == selected_date.weekday()))
    if not hours:
        return []
    start = datetime.combine(selected_date, hours.start_time)
    end = datetime.combine(selected_date, hours.end_time)
    booked = set(db.scalars(select(Appointment.starts_at).where(
        Appointment.doctor_id == doctor_id, Appointment.status == "booked",
        Appointment.starts_at >= start, Appointment.starts_at < end)).all())
    slots, current = [], start
    while current + timedelta(minutes=30) <= end:
        if current >= _clinic_now() and current not in booked:
            slots.append(current)
        current += timedelta(minutes=30)
    return slots

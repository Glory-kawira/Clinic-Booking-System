from datetime import datetime, time
import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool
from app.database import Base
from app.models import Doctor, Patient, WorkingHour
from app.services import book, cancel, reschedule, available_slots, BookingError
import app.services as services

@pytest.fixture
def db(monkeypatch):
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(engine)
    Session = sessionmaker(bind=engine, autoflush=False)
    session = Session()
    monkeypatch.setattr(services, "_clinic_now", lambda: datetime(2027, 1, 1, 7, 0))
    doctor = Doctor(full_name="Dr Test", specialty="General Practice",
                    working_hours=[WorkingHour(weekday=4, start_time=time(8), end_time=time(10))])
    patient = Patient(full_name="Test Patient", email="patient@example.com")
    session.add_all([doctor, patient]); session.commit()
    yield session
    session.close(); Base.metadata.drop_all(engine); engine.dispose()

def test_book_and_prevent_duplicate_slot(db):
    appointment = book(db, 1, 1, datetime(2027, 1, 1, 8, 0))
    assert appointment.status == "booked"
    with pytest.raises(BookingError, match="already booked"):
        book(db, 1, 1, datetime(2027, 1, 1, 8, 0))

def test_cancel_releases_slot_and_repeat_cancel_fails(db):
    appointment = book(db, 1, 1, datetime(2027, 1, 1, 8, 0))
    cancel(db, appointment.id, "Patient requested cancellation")
    replacement = book(db, 1, 1, datetime(2027, 1, 1, 8, 0))
    assert replacement.id != appointment.id
    with pytest.raises(BookingError, match="already been cancelled"):
        cancel(db, appointment.id, "Again")

def test_reschedule_moves_appointment(db):
    appointment = book(db, 1, 1, datetime(2027, 1, 1, 8, 0))
    moved = reschedule(db, appointment.id, datetime(2027, 1, 1, 8, 30))
    assert moved.starts_at == datetime(2027, 1, 1, 8, 30)
    assert datetime(2027, 1, 1, 8, 0) in available_slots(db, 1, datetime(2027, 1, 1).date())

def test_reject_outside_hours_and_non_slot_time(db):
    with pytest.raises(BookingError, match="outside"):
        book(db, 1, 1, datetime(2027, 1, 1, 10, 0))
    with pytest.raises(BookingError, match="30-minute boundary"):
        book(db, 1, 1, datetime(2027, 1, 1, 8, 15))

def test_cancelled_appointment_cannot_be_rescheduled(db):
    appointment = book(db, 1, 1, datetime(2027, 1, 1, 8, 0))
    cancel(db, appointment.id, "Change of plans")
    with pytest.raises(BookingError, match="cannot be rescheduled"):
        reschedule(db, appointment.id, datetime(2027, 1, 1, 8, 30))

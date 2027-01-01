from datetime import date
from fastapi import FastAPI, Depends, Query
from fastapi.responses import JSONResponse
from sqlalchemy import select
from sqlalchemy.orm import Session
from sqlalchemy.exc import IntegrityError
from fastapi import HTTPException
from .database import Base, engine, get_db
from .models import Doctor, Patient, WorkingHour, Appointment
from .schemas import (PatientCreate, PatientOut, DoctorOut, AppointmentCreate,
                      AppointmentOut, AvailabilityOut, CancelRequest, RescheduleRequest)
from .services import BookingError, book, cancel, reschedule, available_slots, _clinic_now

app = FastAPI(title="Savannah Clinic Booking API", version="1.0.0",
              description="REST API for clinic doctor availability and appointment booking.")
Base.metadata.create_all(bind=engine)

@app.exception_handler(BookingError)
def booking_error_handler(request, exc: BookingError):
    return JSONResponse(status_code=exc.status_code, content={"detail": exc.message})

@app.get("/health", tags=["system"])
def health():
    return {"status": "healthy"}

@app.get("/doctors", response_model=list[DoctorOut], tags=["doctors"])
def list_doctors(db: Session = Depends(get_db)):
    return db.scalars(select(Doctor).order_by(Doctor.id)).all()

@app.post("/patients", response_model=PatientOut, status_code=201, tags=["patients"])
def create_patient(payload: PatientCreate, db: Session = Depends(get_db)):
    patient = Patient(full_name=payload.full_name.strip(), email=str(payload.email).lower(), phone=payload.phone)
    db.add(patient)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status_code=409, detail="A patient with this email address already exists.")
    db.refresh(patient)
    return patient

@app.post("/appointments", response_model=AppointmentOut, status_code=201, tags=["appointments"])
def create_appointment(payload: AppointmentCreate, db: Session = Depends(get_db)):
    return book(db, payload.doctor_id, payload.patient_id, payload.starts_at)

@app.get("/doctors/{doctor_id}/availability", response_model=AvailabilityOut, tags=["doctors"])
def doctor_availability(doctor_id: int, date: date = Query(...), db: Session = Depends(get_db)):
    return {"doctor_id": doctor_id, "date": date, "available_slots": available_slots(db, doctor_id, date)}

@app.patch("/appointments/{appointment_id}/cancel", response_model=AppointmentOut, tags=["appointments"])
def cancel_appointment(appointment_id: int, payload: CancelRequest, db: Session = Depends(get_db)):
    return cancel(db, appointment_id, payload.reason)

@app.patch("/appointments/{appointment_id}/reschedule", response_model=AppointmentOut, tags=["appointments"])
def reschedule_appointment(appointment_id: int, payload: RescheduleRequest, db: Session = Depends(get_db)):
    return reschedule(db, appointment_id, payload.starts_at)

@app.get("/patients/{patient_id}/appointments", response_model=list[AppointmentOut], tags=["patients"])
def patient_appointments(patient_id: int, db: Session = Depends(get_db)):
    if not db.get(Patient, patient_id):
        raise BookingError("Patient not found.", 404)
    return db.scalars(select(Appointment).where(
        Appointment.patient_id == patient_id,
        Appointment.status == "booked",
        Appointment.starts_at >= _clinic_now()
    ).order_by(Appointment.starts_at)).all()

@app.on_event("startup")
def seed_demo_data():
    # Seed five demo doctors and Monday-Friday 08:00-17:00 schedules on an empty database.
    from datetime import time
    from .database import SessionLocal
    db = SessionLocal()
    try:
        if db.scalar(select(Doctor.id).limit(1)) is None:
            names = [
                ("Dr. Amina Wanjiku", "General Practice"),
                ("Dr. Brian Otieno", "Paediatrics"),
                ("Dr. Carol Njeri", "Dermatology"),
                ("Dr. David Mwangi", "Cardiology"),
                ("Dr. Esther Achieng", "Family Medicine"),
            ]
            for name, specialty in names:
                doctor = Doctor(full_name=name, specialty=specialty)
                doctor.working_hours = [WorkingHour(weekday=day, start_time=time(8, 0), end_time=time(17, 0))
                                        for day in range(5)]
                db.add(doctor)
            db.commit()
    finally:
        db.close()

from datetime import date, datetime, time
from pydantic import BaseModel, ConfigDict, EmailStr, Field

class PatientCreate(BaseModel):
    full_name: str = Field(min_length=2, max_length=120)
    email: EmailStr
    phone: str | None = Field(default=None, max_length=30)

class PatientOut(PatientCreate):
    model_config = ConfigDict(from_attributes=True)
    id: int

class DoctorOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    full_name: str
    specialty: str

class AppointmentCreate(BaseModel):
    doctor_id: int
    patient_id: int
    starts_at: datetime

class CancelRequest(BaseModel):
    reason: str = Field(min_length=3, max_length=500)

class RescheduleRequest(BaseModel):
    starts_at: datetime

class AppointmentOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    doctor_id: int
    patient_id: int
    starts_at: datetime
    status: str
    cancellation_reason: str | None

class AvailabilityOut(BaseModel):
    doctor_id: int
    date: date
    available_slots: list[datetime]

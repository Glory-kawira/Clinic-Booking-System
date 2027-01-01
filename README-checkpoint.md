# Savannah Informatics — Clinic Appointment Booking API

A REST API for a small clinic with five doctors. Patients can view a doctor's available 30-minute appointments, book a slot, cancel an appointment, and reschedule an active appointment.

## Technology

- Python 3.12+
- FastAPI and Pydantic v2
- SQLAlchemy 2.x
- PostgreSQL in production; SQLite is supported for local development and automated tests
- Pytest
- GitHub Actions and Render

## Section 1 — System design

### Architecture

The API uses a layered design: HTTP routes receive and validate requests; Pydantic schemas define the request and response contracts; service functions implement booking rules; SQLAlchemy models persist data; and the relational database enforces important integrity constraints. The interactive API documentation is available at `/docs`.

### Data model

| Model | Important fields | Purpose |
|---|---|---|
| Doctor | id, full_name, specialty | Represents a clinician |
| WorkingHour | doctor_id, weekday, start_time, end_time | Defines the doctor's recurring weekly schedule (Monday=0) |
| Patient | id, full_name, email, phone | Identifies a patient; email is unique |
| Appointment | doctor_id, patient_id, starts_at, status, cancellation_reason | Stores bookings and retains cancellation history |

A doctor has one working-hours interval per weekday in this initial version. A 30-minute appointment must fit entirely inside that interval. Doctors and working hours are separate records so schedules can be changed without changing appointment history.

### Booking and concurrency decisions

1. The API validates that the doctor and patient exist, the requested time is not in the past, the start is on a 00- or 30-minute boundary, and the full 30-minute slot falls within the doctor's working hours.
2. Only appointments with status `booked` occupy a slot. Cancellation changes the status to `cancelled` and records the reason; the row is retained for an audit trail.
3. A partial unique database index on `(doctor_id, starts_at)` where `status = 'booked'` is the final protection against concurrent double-booking. Application-level availability checks alone are not sufficient because two requests can pass a check before either commits.
4. Rescheduling validates the new slot before changing the existing appointment. The database constraint protects the update if another request books the target slot concurrently.
5. Availability is calculated from the doctor's working hours in 30-minute increments, excluding past and actively booked slots.

### Assumptions and trade-offs

- Clinic timezone defaults to `Africa/Nairobi` and can be changed with `CLINIC_TIMEZONE`. Naive request datetimes are interpreted as clinic-local time; offset-aware datetimes are converted to the clinic timezone.
- The initial schedule is Monday–Friday, 08:00–17:00, for five seeded demonstration doctors. The brief does not provide actual doctor names or schedules, so these are sample values and should be replaced with clinic-approved data.
- The first version supports one continuous working interval per doctor per weekday. Breaks, split shifts, leave, public holidays and exceptional closures would be added as schedule exceptions in a production extension.
- Authentication, authorization, patient consent, notifications, payment and medical-record functionality are outside the stated assessment scope. They would be required or considered before real patient use. Do not put real patient data into this demo deployment.
- SQLite is convenient for local tests. PostgreSQL is selected for deployment. The database-level partial unique index is supported by both.

## Section 2 — API implementation

### Endpoints

| Method | Endpoint | Behaviour |
|---|---|---|
| GET | `/health` | Health check |
| GET | `/doctors` | List doctors |
| POST | `/patients` | Create a patient (supporting endpoint) |
| POST | `/appointments` | Book a valid, unoccupied slot |
| GET | `/doctors/{doctor_id}/availability?date=YYYY-MM-DD` | Return available 30-minute slots |
| PATCH | `/appointments/{appointment_id}/cancel` | Cancel with a reason; repeated cancellation returns 409 |
| PATCH | `/appointments/{appointment_id}/reschedule` | Move an active appointment to a validated slot |
| GET | `/patients/{patient_id}/appointments` | Bonus: upcoming active appointments, sorted by time |

The API returns meaningful `400` validation errors, `404` for missing resources, and `409` for conflicts such as an occupied slot, duplicate patient email, or invalid state transition. FastAPI's schema validation returns `422` for malformed request bodies.

### Example requests

Create a patient:

```bash
curl -X POST http://localhost:8000/patients \
  -H 'Content-Type: application/json' \
  -d '{"full_name":"Jane Doe","email":"jane@example.com","phone":"0712345678"}'
```

Book a slot (replace IDs with values from your database):

```bash
curl -X POST http://localhost:8000/appointments \
  -H 'Content-Type: application/json' \
  -d '{"doctor_id":1,"patient_id":1,"starts_at":"2027-01-04T09:00:00+03:00"}'
```

Check availability:

```bash
curl 'http://localhost:8000/doctors/1/availability?date=2027-01-04'
```

Cancel:

```bash
curl -X PATCH http://localhost:8000/appointments/1/cancel \
  -H 'Content-Type: application/json' \
  -d '{"reason":"Patient requested cancellation"}'
```

Reschedule:

```bash
curl -X PATCH http://localhost:8000/appointments/1/reschedule \
  -H 'Content-Type: application/json' \
  -d '{"starts_at":"2027-01-04T10:30:00+03:00"}'
```

## Run locally

1. Install Python 3.12 or later.
2. Create and activate a virtual environment.
3. Install dependencies: `pip install -r requirements.txt`.
4. Optionally set `DATABASE_URL`. Without it, the app uses a local SQLite file named `clinic.db`.
5. Start the API: `uvicorn app.main:app --reload`.
6. Open `http://127.0.0.1:8000/docs` to explore and call the endpoints.

The application creates its tables and seeds five sample doctors with weekday schedules on startup when the doctors table is empty. Create a patient through `POST /patients` before booking an appointment.

### Tests

Run `pytest -q`. The current tests cover booking, duplicate-slot prevention, cancellation and slot release, rescheduling, cancelled-appointment state rules, working-hour boundaries and 30-minute alignment. Tests use an isolated in-memory SQLite database.

## Section 3 — Deployment and CI/CD

`render.yaml` describes a Render web service and managed PostgreSQL database. To deploy:

1. Push this project to a GitHub repository.
2. In Render, create a Blueprint from the repository and review the proposed web service and database.
3. Deploy the Blueprint. Render supplies `DATABASE_URL`; `CLINIC_TIMEZONE` is set to `Africa/Nairobi`.
4. Copy the public service URL and verify `/health` and `/docs`.
5. In the GitHub repository, add an Actions secret named `RENDER_DEPLOY_HOOK` containing the Render deploy-hook URL for the web service.
6. Set `main` as the designated deployment branch.

The workflow in `.github/workflows/ci-cd.yml` runs Pytest for every pull request targeting `main`. On a push to `main` (including a merged pull request), it first runs the test job and then calls the Render deploy hook. Deployment therefore occurs only after tests pass. The secret must be configured by the repository owner; no live deployment URL or secret is included in this source package.

**Public application URL:** Add the actual Render URL here after deployment, for example `https://your-service-name.onrender.com`.

## Section 4 — AI reflection (personalise before submission)

The assessment asks for an honest account of how AI was used. The following is a draft based on the development workflow for this project. Edit it so it accurately describes what you personally did, the prompts you actually used, and the checks you performed. Do not claim to have independently performed checks that you have not performed.

1. **What I used AI for:** I used an AI assistant to help interpret the requirements, compare implementation options, structure the FastAPI project, draft model and endpoint code, identify edge cases in booking and cancellation, and prepare documentation and test cases. I reviewed the generated material rather than treating it as automatically correct.
2. **An example where AI improved the work:** I asked for a safe way to prevent two patients booking the same doctor and start time at nearly the same moment. The suggestion to combine an application-level availability check with a database-level partial unique index improved the design because the database constraint remains effective when concurrent requests race.
3. **An example where AI output was incomplete or wrong:** AI-generated code can overlook deployment-specific details or assume that a time is in the server's timezone. I addressed this by making the clinic timezone explicit and documenting how request datetimes are interpreted. Before submission, I will run the tests and verify the behaviour against the actual deployed environment.
4. **Two decisions made without AI:** (a) I chose to retain cancelled appointment records and store a cancellation reason rather than deleting them, because preserving booking history is useful for traceability. (b) I kept authentication and clinical-record features outside this assessment's scope rather than adding unrequested complexity. These decisions follow the stated requirements and keep the first version focused.

## Before submission checklist

- [ ] Replace demonstration doctor names and schedules if the employer supplies actual values.
- [ ] Run the test suite locally and resolve any failures.
- [ ] Push the code to GitHub and confirm the Actions workflow passes.
- [ ] Configure the Render deploy-hook secret and deploy the service.
- [ ] Test all required endpoints against the public deployment.
- [ ] Add the real public URL to this README.
- [ ] Personalise and verify the AI reflection.
- [ ] Share the repository and deployed application links with Savannah Informatics.

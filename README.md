# MediConnect & Smart Schedule in Cities
### Intelligent Urban Healthcare Appointment Scheduling & Family Care System
**A Computer Science & Engineering (CSE) Mini-Project Demonstration**

---

## 📌 1. Project Overview
**MediConnect & Smart Schedule in Cities** is a robust, full-stack healthcare web application engineered to solve severe outpatient crowding and scheduling bottlenecks in premier hospitals across Bengaluru and Karnataka. Built strictly with standard web technologies (**Python 3.14, Flask, SQLite3, HTML5, CSS3, Vanilla JavaScript**), it requires zero paid third-party APIs and operates completely offline post-installation.

### Key Highlights
- **Real-Time Dynamic Slot Booking**: 14-day rolling window, 30-minute intervals (9:00 AM – 5:00 PM IST).
- **Email Notifications via Gmail SMTP**: Real-time email dispatch using Python `smtplib` when appointments are **booked**, **rescheduled**, or **cancelled**. Reads credentials securely from a `.env` file with zero hardcoding.
- **Fault-Tolerant Email Resilience**: If email delivery fails (e.g. invalid credentials, timeout, or no internet), the booking/reschedule/cancellation **always succeeds** and displays an informative warning alert.
- **Realistic Bengaluru Doctor Pricing & Free Public Healthcare**: Doctor consultation fees set to realistic Bengaluru rates (general physicians ₹100–200, specialists ₹300–500, senior consultants max ₹800) plus **3 Free Government Hospital Doctors (₹0)** at Victoria and Bowring hospitals with prominent **"Free" badges** and zero-cost booking.
- **Smart Rescheduling Algorithm**: Suggests the next nearest available openings for the same doctor when a slot is occupied.
- **Strict Concurrency & ACID Integrity**: Partial SQLite UNIQUE index on `(doctor_id, date, time) WHERE status = 'CONFIRMED'` and write-lock transactions prevent double bookings under high-load simultaneous requests.
- **Dynamic Slot Recovery**: Cancellations (> 2 hours prior) and atomic reschedules instantly free slots for other patients without orphaned locks.
- **Family Health Coordination Hub**: Privacy-preserving separate patient accounts with mutual consent invite/accept/revoke workflow and strict anti-IDOR authorization.
- **Multilingual Localization**: Full support for **English**, **Kannada (ಕನ್ನಡ)**, **Hindi (हिन्दी)**, **Telugu (తెలుగు)**, **Tamil (தமிழ்)**, and **Malayalam (മലയാളം)** with Google Font typography stacks (`Noto Sans Devanagari`, `Noto Sans Telugu`, `Noto Sans Kannada`).

---

## 🗂️ 2. Project Folder Structure

```
Medi connect/
├── app.py                      # Flask Controller, Route Handlers, Email Triggers & Security
├── config.py                   # System Configuration, .env loader, IST timezone, Slot Rules
├── database.py                 # SQLite WAL connection, Schema Initialization & Constraints
├── email_service.py            # Python smtplib Gmail SMTP Integration (Booking, Reschedule, Cancel, Test)
├── notification_service.py     # In-App Notifications (4 Languages), Dual Dispatch & Offline DB
├── test_email.py               # CLI SMTP Diagnostic Script to verify Gmail App Password
├── seed.py                     # Database Seeder (7 Hospitals, 16 Doctors, Family Head Ramesh & Member Priya)
├── requirements.txt            # Core dependencies (Flask, Werkzeug, Jinja2, etc.)
├── run_tests.py                # Automated Test Suite (14 Comprehensive Tests covering all objectives)
├── mediconnect.db              # SQLite Database (Auto-created & seeded on first run)
├── .env                        # Local Environment file for Gmail SMTP credentials (never committed)
├── .env.example                # Example template for environment setup
├── translations/
│   ├── en.json                 # English Translation Dictionary (200+ keys)
│   ├── kn.json                 # Kannada Translation Dictionary (ಕನ್ನಡ)
│   ├── hi.json                 # Hindi Translation Dictionary (हिन्दी - Noto Sans Devanagari)
│   ├── te.json                 # Telugu Translation Dictionary (తెలుగు - Noto Sans Telugu)
│   ├── ta.json                 # Tamil Translation Dictionary (தமிழ்)
│   └── ml.json                 # Malayalam Translation Dictionary (മലയാളം)
├── static/
│   ├── css/
│   │   └── style.css           # Healthcare Theme, Multilingual Typography, Bell Badge & Print Styles
│   └── js/
│       ├── main.js             # Notification dismiss, confirmation modal & print handling
│       └── booking.js          # Interactive slot matrix & smart suggestions click handlers
└── templates/
    ├── base.html               # Base layout, navbar with 6-language switcher, bell icon & unread badge
    ├── index.html              # Landing page, statistics counter, core features, top doctors & Free badges
    ├── login.html              # Patient login with quick demo-fill credentials buttons
    ├── register.html           # User registration with multilingual preference & input validation
    ├── dashboard.html          # Patient Dashboard: upcoming visits, quick actions, family summary
    ├── doctors.html            # Find Doctors Directory with search, specialty filter & Free badges
    ├── doctor_detail.html      # Doctor profile, hospital address, 14-day calendar, Free badge & slots
    ├── book.html               # Booking form with patient picker (self/family) & Free badge indicator
    ├── confirmation.html       # Official booking confirmation receipt with printable view & Free status
    ├── appointments.html       # My Appointments: Family Head separate member history filters & "Booked by"
    ├── reschedule.html         # Reschedule view with smart alternatives & safety guarantee
    ├── family.html             # Family Hub: Invite, Accept, Reject, Revoke, Member list
    ├── notifications.html      # In-App Notifications page with 4-language display & read-state controls
    ├── test_email.html         # Dedicated /test-email diagnostics page for checking Gmail SMTP setup
    └── language.html           # Dedicated language preference settings page
```

---

## 📧 3. Gmail SMTP Email Setup Guide

MediConnect uses Python's built-in `smtplib` library with Gmail SMTP (`smtp.gmail.com:587` with TLS) to send transactional confirmation emails directly to the patient's registered email address and the family head.

### Why Gmail Confirmation Emails May Not Send Initially
1. **Empty Credentials**: In a freshly cloned repository, `.env` contains empty values (`GMAIL_ADDRESS=` and `GMAIL_APP_PASSWORD=`).
2. **Standard Google Password Disallowed**: Google blocks regular account passwords on SMTP port 587. You must generate a **16-character Google App Password** with 2-Step Verification enabled.

### Step-by-Step Gmail SMTP Configuration

1. **Enable 2-Step Verification on Google**:
   - Visit [Google Account Security](https://myaccount.google.com/security).
   - Ensure **2-Step Verification** is turned ON for your Google Account.

2. **Generate a 16-Character App Password**:
   - Go to [Google App Passwords](https://myaccount.google.com/apppasswords).
   - Under *App Name*, enter `MediConnect` and click **Create**.
   - Google will display a 16-character passcode (e.g. `abcd efgh ijkl mnop`).

3. **Configure your `.env` File**:
   Create or edit the `.env` file in the project root directory:
   ```env
   # Gmail SMTP Configuration for MediConnect
   GMAIL_ADDRESS=your.real.email@gmail.com
   GMAIL_APP_PASSWORD=abcdefghijklmnop
   SMTP_HOST=smtp.gmail.com
   SMTP_PORT=587
   ```

4. **Verify Setup via `/test-email` Page or CLI Script**:
   - **Web Interface**: Navigate to [http://localhost:5000/test-email](http://localhost:5000/test-email) in your browser. Enter any recipient email address and click **Send Test Verification Email**.
     - If successful: Displays `✓ Test email successfully sent to [recipient] via Gmail SMTP!`.
     - If failure: Shows the **exact error** (e.g. `Gmail Authentication Failed (535): Username and Password not accepted`, or `Gmail SMTP credentials not configured`).
   - **CLI Script**: Run the diagnostic CLI tool directly from terminal:
     ```bash
     python test_email.py recipient@example.com
     ```

### Email Triggers & Dual Notifications

| Trigger Event | Recipient | Content Sent |
| :--- | :--- | :--- |
| **New Booking** | Member (`patient_id`) & Head (`head_id`) | Reference ID, Patient name, Booked by (Head name), Doctor name & specialty, Hospital, Slot date/time, Fee ("Free" if ₹0), Outpatient guidance |
| **Reschedule** | Member (`patient_id`) & Head (`head_id`) | Reference ID, Patient name, Managed by (Head name), Doctor name, NEW appointment date & time, Old released slot, Hospital location |
| **Cancellation** | Member (`patient_id`) & Head (`head_id`) | Reference ID, Patient name, Cancelled by (Head name), Doctor name, Released appointment slot, Cancellation confirmation |

### Fault-Tolerant Delivery Guarantee
If email sending fails due to unconfigured credentials, invalid App Password, network outage, or SMTP timeout:
1. The appointment booking, reschedule, or cancellation **always succeeds 100%**.
2. A visible warning alert (`alert-warning`) is immediately displayed on the screen with the **exact error reason**:  
   `"Appointment confirmed, but email notification could not be sent. Please check email setup. (Gmail SMTP credentials not configured. Please set GMAIL_ADDRESS and GMAIL_APP_PASSWORD in .env)"`
3. The in-app notification is still safely persisted to the database and appears under the navbar bell icon.

---

## 👨‍👩‍👧‍👦 4. Family Head Role & Privacy-Preserving Coordination

Each registered family has a designated **Family Head** (`users.is_family_head = 1, users.family_role = 'HEAD'`).

### Demo Family Setup
- **Ramesh Kumar** (`ramesh@example.com`): **Family Head**.
- **Priya Kumar** (`priya@example.com`): **Family Member** (Spouse), pre-linked with status `ACCEPTED`.
- **Suresh Gowda** (`suresh@example.com`): **Independent User** (Unlinked, testing privacy isolation).

### Family Head Capabilities
1. **View All Family Members**: The head can view all linked family members from `/family`, `/dashboard`, and `/appointments`.
2. **Book for Any Member**: On `/book/<doctor_id>`, the head can select self or any approved family member from the dropdown. The booking is recorded with `patient_id = [member_id]` and `booked_by_user_id = [head_id]`.
3. **Reschedule for Any Member**: The head can reschedule appointments for any approved family member from `/appointments` or `/reschedule/<appt_id>`.
4. **Cancel for Any Member**: The head can cancel appointments for any approved family member (> 2 hours prior).
5. **Separate Member Appointment History**: On `/appointments`, a dedicated Family Head filter bar allows filtering by:
   - **All Family**
   - **👤 Ramesh Kumar (Self)**
   - **👨‍👩‍👧 Priya Kumar**
   Each member's history stays completely separated and clean.
6. **"Booked by: [head name]" Display**: Every appointment booked by the head prominently displays **`Booked by: Ramesh Kumar`** on confirmation receipts, the appointments table, and the dashboard.

### Privacy & Anti-IDOR Security Isolation
- **Member Access**: Regular members (like Priya) see only their own appointments. They can see "Booked by: Ramesh Kumar" on appointments booked by the head. Members **cannot** manage (view, reschedule, or cancel) appointments belonging to the Head or any other user.
- **Unlinked Users (Suresh)**: Unlinked users can **never** see Ramesh or Priya's appointments. If an unlinked user tampers with URLs (e.g. `/confirmation/<id>`, `/reschedule/<id>`, `/appointments/cancel/<id>`, or `/appointments?patient_id=<id>`), access is strictly rejected with a 403 Forbidden / "Access Denied" response.

---

## 🔔 5. In-App Notifications System & Bell Badge

MediConnect features an offline-first **In-App Notifications System** powered by SQLite (`notifications` table):

### Key Characteristics
1. **Navbar Bell Icon & Unread Counter**:
   - Logged-in users see a bell icon (`🔔`) in the navbar.
   - If there are unread notifications, a red badge with the exact unread count (e.g., `2`) is displayed in real time.
2. **Dedicated Notifications Page (`/notifications`)**:
   - Lists all notifications with status badges (`📅 Booking`, `🔄 Rescheduled`, `✕ Cancelled`, `ℹ️ Info`).
   - Unread notifications are highlighted with a `NEW` badge and accent border.
   - Includes one-click **"Mark as read"** and **"Mark All as Read"** buttons.
   - Direct link to view appointment receipt (`/confirmation/<appt_id>`).
3. **Dual Notifications for Family Events**:
   - Whenever an appointment is booked, rescheduled, or cancelled for a member, notifications are dispatched to **BOTH** the member and the family head.
4. **Multilingual Translations in 4 Regional Languages**:
   - Notification titles and messages are stored in all four primary languages:
     - **English** (`title_en`, `message_en`)
     - **Kannada** (`title_kn`, `message_kn`)
     - **Hindi** (`title_hi`, `message_hi`)
     - **Telugu** (`title_te`, `message_te`)
   - When the user switches languages via the navbar, notifications dynamically render in that language.
5. **100% Offline Durability**:
   - Stored directly in the local SQLite database. Works flawlessly even if internet connectivity drops or Gmail SMTP fails.

---

## 💰 4. Realistic Bengaluru Consultation Fees & Free Public Healthcare

Doctor consultation fees in MediConnect reflect realistic Bengaluru market pricing:

| Tier / Category | Fee Range | Examples in MediConnect |
| :--- | :--- | :--- |
| **Government Hospital Free Doctors** | **₹0 (Free)** | Dr. Manjunath Gowda (Orthopedics, Bowring Hospital)<br>Dr. Kavitha Rajan (Ophthalmology, Victoria Hospital)<br>Dr. Harish Prasad (Nephrology, Victoria Hospital) |
| **General Physicians** | **₹100 – ₹200** | Dr. Anand Kulkarni (General Medicine - ₹150) |
| **Medical Specialists** | **₹300 – ₹500** | Dr. Radhika Shenoy (Pediatrics - ₹350)<br>Dr. Soumya Hegde (Dermatology - ₹400)<br>Dr. Priya Darshini (Gynecology - ₹450)<br>Dr. Vinayaka Murthy (Urology - ₹500) |
| **Senior Consultants** | **At most ₹800** | Dr. Arvind Rao (Cardiology - ₹750)<br>Dr. Vikramaditya Joshi (Neurology - ₹800)<br>Dr. Deepa Narayan (Oncology - ₹800)<br>Dr. Ranganath Bhat (Pulmonology - ₹700) |

### "Free" Public Healthcare Badge & Display
- **"Free" Badge**: Prominently displayed on doctor cards (`/doctors`, `/`), profile pages (`/doctors/<id>`), and booking screens (`/book/<id>`).
- **Display Rule**: Everywhere a doctor's fee is rendered, ₹0 is formatted as **"Free"** (never "₹0").
- **Booking Compatibility**: Appointments with Free doctors book normally through the standard workflow with zero barriers.

---

## 🌐 5. Multilingual Localizations (6 Languages)

MediConnect provides complete localization across navigation, buttons, forms, doctor specializations, and success/error messages:

| Language | Code | Font Stack | Native Script |
| :--- | :---: | :--- | :--- |
| **English** | `en` | `Noto Sans`, system-ui | English |
| **Kannada** | `kn` | `Noto Sans Kannada`, `Tunga` | ಕನ್ನಡ |
| **Hindi** | `hi` | `Noto Sans Devanagari` | हिन्दी |
| **Telugu** | `te` | `Noto Sans Telugu` | తెలుగు |
| **Tamil** | `ta` | `Noto Sans Tamil` | தமிழ் |
| **Malayalam**| `ml` | `Noto Sans Malayalam` | മലയാളം |

- **One-Click Switcher**: Accessible from the top navbar pill and the dedicated `/language-settings` page.
- **Persistent Preferences**: Language choice is automatically saved per user in the database profile (`users.preferred_language`) and maintained in the session across every page.

---

## 🚀 6. Installation & One-Command Run

### Prerequisites
- Python 3.10+ (Tested on Python 3.14)
- Pip (Python Package Manager)

### Step 1: Clone or Navigate to Directory
```bash
cd "c:\Users\jsree\OneDrive\Tài liệu\Medi connect"
```

### Step 2: Install Dependencies
```bash
pip install -r requirements.txt
```

### Step 3: Start the Application (ONE Command)
```bash
python app.py
```
*The SQLite database is initialized and seeded with Bengaluru hospitals, realistic fees, Free doctors, and demo accounts on first run.*

### Step 4: Access in Web Browser
Open your browser and navigate to:
```
http://localhost:5000
```

---

## 🔑 7. Demo Account Credentials

| Account Name | Email Address | Password | Phone | Role / Setup |
| :--- | :--- | :--- | :--- | :--- |
| **Ramesh Kumar** | `ramesh@example.com` | `Demo@123` | `9876543210` | Family Head (Linked with Priya) |
| **Priya Kumar** | `priya@example.com` | `Demo@123` | `9876543211` | Linked Spouse (Mutual permission active) |
| **Suresh Gowda** | `suresh@example.com` | `Demo@123` | `9876543212` | Independent User (Unlinked, testing IDOR blocks) |

---

## 🧪 8. Automated Test Suite & Results

The test suite in `run_tests.py` verifies all 14 scenarios including multithreading concurrency, multilingual switching across all 4 languages, pricing, email resilience, Family Head role, and dual in-app/email notifications.

### Running Tests
```bash
python run_tests.py
```

### Verified Test Output
```text
======================================================================
MEDICONNECT & SMART SCHEDULE IN CITIES - AUTOMATED TEST SUITE
======================================================================
Seeding database with premier Bengaluru healthcare data...
Database seeded successfully with 7 hospitals, 16 doctors, 3 demo accounts, and family linkage!

[TEST 1] Testing: Book a free slot...
  -> SUCCESS: Slot booked and confirmed in database.

[TEST 2] Testing: Book an occupied slot (must be rejected)...
  -> SUCCESS: Occupied slot booking rejected; double booking prevented.

[TEST 3] Testing: Smart reschedule suggestions...
  -> SUCCESS: Smart suggestions returned 5 valid future slots.

[TEST 4] Testing: Cancel and confirm slot is available again (Slot Recovery)...
  -> SUCCESS: Cancelled appointment released slot and was successfully re-booked.

[TEST 5] Testing: Failed reschedule keeps old slot intact...
  -> SUCCESS: Failed reschedule safely rolled back; old slot untouched.

[TEST 6] Testing: Family invite, accept, revoke and permissions...
  -> SUCCESS: Full family workflow (invite -> accept -> book for member -> revoke) passed.

[TEST 7] Testing: Unauthorized access attempt blocked...
  -> SUCCESS: Unauthorized URL tampering blocked across all endpoints.

[TEST 8] Testing: English, Kannada, Hindi, and Telugu switching on all pages...
  -> SUCCESS: Multilingual language switcher works across all pages in English, Kannada, Hindi, and Telugu.

[TEST 9] Testing: Two simultaneous bookings of the same slot (Concurrency)...
  -> SUCCESS: Out of 2 simultaneous requests, 1 succeeded and 1 was safely blocked without race conditions.

[TEST 10] Testing: Realistic Bengaluru pricing & Free doctors...
  -> SUCCESS: Realistic Bengaluru pricing verified and Free ₹0 doctors display 'Free' and book normally.

[TEST 11] Testing: Email notifications & failure resilience...
  -> SUCCESS: Email confirmation verified and booking successfully falls back with warning if sending fails.

[TEST 12] Testing: Family Head Role, Separate Histories & Privacy Isolation...
  -> SUCCESS: Family Head can book, reschedule, cancel for members; histories separate; isolation enforced.

[TEST 13] Testing: Dual in-app notifications, bell icon, unread count & 4 languages...
  -> SUCCESS: Dual notifications dispatched to member & head in 4 languages; bell badge & offline storage verified.

[TEST 14] Testing: /test-email diagnostic page & dual email sending...
  -> SUCCESS: /test-email page verified; dual emails dispatched to member and head via Gmail SMTP.

----------------------------------------------------------------------
Ran 14 tests in 41.503s

OK
```

---

## 🏛️ 9. Database Schema & Entity-Relationship (ER) Diagram

The system employs SQLite in **Write-Ahead Logging (WAL)** mode with enforced foreign keys (`PRAGMA foreign_keys = ON;`).

```mermaid
erDiagram
    USERS ||--o{ APPOINTMENTS : "books / patient"
    USERS ||--o{ FAMILY_LINKS : "sender / receiver"
    USERS ||--o{ NOTIFICATIONS : "receives"
    HOSPITALS ||--o{ DOCTORS : "employs"
    DOCTORS ||--o{ APPOINTMENTS : "conducts"
    APPOINTMENTS ||--o| APPOINTMENTS : "rescheduled_to"

    USERS {
        int id PK
        string email UK
        string password_hash
        string full_name
        string phone UK
        string preferred_language
        int is_family_head "1 for Head, 0 for Member"
        string family_role "HEAD or MEMBER"
        string created_at
    }

    HOSPITALS {
        int id PK
        string name
        string name_kn
        string area
        string city
        string address
        string phone
        string emergency_contact
    }

    DOCTORS {
        int id PK
        int hospital_id FK
        string name
        string name_kn
        string specialization
        string qualifications
        int experience_years
        float consultation_fee
        float rating
        text bio
        text bio_kn
    }

    APPOINTMENTS {
        int id PK
        string reference_no UK
        int patient_id FK
        int booked_by_user_id FK
        int doctor_id FK
        string appointment_date
        string appointment_time
        string status "CONFIRMED | CANCELLED | RESCHEDULED | COMPLETED"
        text reason
        string created_at
        int rescheduled_to_id FK
        string cancelled_at
    }

    FAMILY_LINKS {
        int id PK
        int sender_id FK
        int receiver_id FK
        string relationship
        string status "PENDING | ACCEPTED | REJECTED | REVOKED"
        string created_at
        string updated_at
    }

    NOTIFICATIONS {
        int id PK
        int user_id FK
        string title
        string message
        string title_en
        string message_en
        string title_kn
        string message_kn
        string title_hi
        string message_hi
        string title_te
        string message_te
        string type "BOOKING | RESCHEDULE | CANCELLATION | INFO"
        int appointment_id FK
        int is_read "0 unread, 1 read"
        string created_at
    }
```

---

## 🎓 10. Top 10 Viva Voce Questions & Answers

#### Q1: How does MediConnect handle email confirmation, and what happens if Gmail SMTP fails?
**Answer**: MediConnect integrates Python's standard `smtplib` library using Gmail's SMTP server (`smtp.gmail.com:587` with TLS). Whenever an appointment is booked, rescheduled, or cancelled, an email is dispatched to the patient and the family head (if booked on behalf of a family member). Credentials are dynamically read from `.env` with App Passwords. If email sending fails (e.g. unconfigured credentials, invalid App Password, or network offline), the action still succeeds 100%, and an informative warning alert is displayed with the exact error.

#### Q2: What is the Family Head role, and how are permissions separated?
**Answer**: Each family has a designated Head (`is_family_head = 1`, e.g. Ramesh Kumar). The head can see all approved family members, and book, reschedule, and cancel appointments for any member. Each member's history remains separate and can be filtered individually. Appointments display `"Booked by: [head name]"`. Regular members (like Priya) see only their own appointments, and unlinked users (like Suresh) can never view or manage other users' records (enforced via `can_manage_patient` anti-IDOR checks).

#### Q3: How do in-app notifications work without internet?
**Answer**: In-app notifications are stored locally in the SQLite `notifications` table. Whenever a booking, reschedule, or cancellation occurs for a member, notifications are generated for BOTH the member and the head. A bell icon in the navbar displays an unread count badge. Because the notifications reside in the local SQLite database, the system is 100% functional offline.

#### Q4: How are notifications translated across 4 languages?
**Answer**: Each notification record stores localized titles and messages across all four primary languages (`title_en`, `title_kn`, `title_hi`, `title_te` and their corresponding `message_*` fields). When a user views `/notifications`, the page renders the text matching their current language preference.

#### Q5: How is double booking prevented under high concurrency?
**Answer**: MediConnect enforces a two-tier protection model:
1. **SQLite `BEGIN IMMEDIATE` Transaction**: Serializes write operations at the database level so concurrent requests queue deterministically.
2. **Partial UNIQUE Index**: `CREATE UNIQUE INDEX idx_active_doctor_slot ON appointments(doctor_id, appointment_date, appointment_time) WHERE status = 'CONFIRMED'`. If two threads race, the database engine enforces the constraint and throws an `IntegrityError`, which rolls back the second transaction and prompts smart rescheduling alternatives.

#### Q6: Why did you use a partial index (`WHERE status = 'CONFIRMED'`) instead of a standard `UNIQUE(doctor_id, date, time)`?
**Answer**: If a standard table-level unique constraint was used, once a slot was booked and later cancelled or rescheduled, that slot could never be re-booked because the cancelled record would still violate the unique constraint. The partial index only indexes active `CONFIRMED` rows. When an appointment is set to `CANCELLED` or `RESCHEDULED`, it is automatically excluded from the index, instantly freeing the slot for other patients.

#### Q7: How does the Smart Rescheduling recommendation algorithm work?
**Answer**: When a chosen slot is occupied, `get_smart_reschedule_suggestions()` is triggered. It takes the requested `doctor_id` and searches outward from the current time up to the 14-day booking limit. It queries the database for all confirmed appointments for that doctor, skips slots that are in the past (in IST) or already booked, and returns the top 5 nearest chronological openings.

#### Q8: How is atomicity guaranteed during an appointment reschedule?
**Answer**: Rescheduling follows a "book-first, release-second" transactional pattern. Inside an atomic transaction (`BEGIN IMMEDIATE`), the system first validates that the new slot is unoccupied and inserts the new appointment. If the new slot fails or is taken, the transaction rolls back and the original appointment remains in `CONFIRMED` status. Only upon successful lock of the new slot is the old appointment updated to `RESCHEDULED`.

#### Q9: How does the application prevent Insecure Direct Object References (IDOR) in family management?
**Answer**: No user can access or manipulate an appointment simply by changing the ID in the URL. Every endpoint queries `can_access_appointment(user_id, appointment)`. This verifies that the logged-in user is either the patient themselves or the authorized Family Head with an active `ACCEPTED` relationship in the `family_links` table. If unauthorized, access is immediately blocked with a 403 Forbidden response.

#### Q10: How is time handled across the application?
**Answer**: The system strictly operates in **Indian Standard Time (IST, UTC+5:30)** using Python's `datetime.timezone(timedelta(hours=5, minutes=30))`. This prevents server time drift issues, correctly disables slots in the past, and calculates the strict 2-hour cancellation cutoff.

---

## ✅ 11. Final Verification Checklist

| Requirement | Description | Status | Verification Detail |
| :--- | :--- | :---: | :--- |
| **Email Sending & Fix** | Gmail SMTP with App Password from `.env`, exact error reporting | **DONE** | Implemented in `email_service.py` & `.env.example`. |
| **Email Setup Page & Script**| `/test-email` page & `test_email.py` diagnostic script | **DONE** | Verified in `test_14` with GET/POST and CLI test. |
| **Email Resilience** | Booking/reschedule/cancel succeeds with warning if email fails | **DONE** | Verified in `test_11` & `test_14`. |
| **Family Head Role** | Ramesh as Head (`is_family_head = 1`), Priya as Member (`is_family_head = 0`) | **DONE** | Verified in seed data & `test_12`. |
| **Head Permissions** | Head can book, reschedule, cancel for any approved member | **DONE** | Verified in `test_12` across all operations. |
| **History Separation** | Each member's history separate, filterable on `/appointments` | **DONE** | Verified in `test_12` with `patient_id` filters. |
| **Booked By Display** | Shows "Booked by: [head name]" on appointments & dashboard | **DONE** | Verified in `test_12` and rendered across templates. |
| **Privacy Isolation** | Members only see own data; unlinked users (Suresh) blocked from data | **DONE** | Verified in `test_07` and `test_12`. |
| **Dual Notifications** | Both member and head notified on booking, reschedule, cancel | **DONE** | Verified in `test_13` (in-app) and `test_14` (email). |
| **In-App Bell & Unread Badge**| Bell icon with live unread counter badge in navbar | **DONE** | Integrated in `base.html` & verified in `test_13`. |
| **Offline Notifications** | Stored in SQLite database, works without internet | **DONE** | SQLite WAL mode persistence verified in `test_13`. |
| **4-Language Translations** | English, Kannada, Hindi, Telugu translations for notifications | **DONE** | Verified in DB records across all 4 language fields. |
| **Automated Tests** | 14 tests covering all requirements with 100% pass rate | **DONE** | `python run_tests.py` ran with 14/14 passing (`OK`). |
| **Family Member Management** | Add, View Details, Edit, Remove family members under one main account | **DONE** | Verified in `test_family_demo_workflow.py`. |
| **Who Is Appointment For?** | Selectable cards (Myself, Family Members, Add New) with persistent banner | **DONE** | Verified in `test_family_demo_workflow.py`. |
| **Simulated SMS Notifications** | Exact booking, reschedule, and cancel SMS dispatched to family member's phone | **DONE** | Verified in `test_family_demo_workflow.py`. |

---

## 👨‍👩‍👧‍👦 12. Family Member Management & Booking Demonstration Guide

### Feature Summary
MediConnect allows a single main account holder (e.g., `ramesh@example.com` / `Demo@123`) to seamlessly manage healthcare, profile details, and doctor appointments for their entire family from one unified dashboard.

### Demonstration Sample Members
- **Lakshmi** – Mother (Age 58, Female, `+91 9876543220`)
- **Ramesh** – Father (Age 62, Male, `+91 9876543210`)
- **Ananya** – Sister (Age 26, Female, `+91 9876543221`)

### Step-by-Step Demonstration Flow
1. **Login**: Sign in with `ramesh@example.com` and `Demo@123`.
2. **Family Members Page**: Click **Family Members** in the main navigation menu (`/family`). View cards for Lakshmi, Ramesh, and Ananya displaying avatars, relationships, mobile numbers, age, gender, and upcoming appointment status.
3. **Add/View Details**:
   - Click **➕ Add Family Member** to add a new relative with name, relationship (Father, Mother, Sister, Brother, Child, Other), mobile number, age, and gender.
   - Click **👁️ View Details** on any card to view their profile, contact, upcoming appointment, and past appointment history.
   - Click **✏️ Edit** to update member details or **🗑️** to remove a member.
4. **Book Appointment Wizard**: Click **Book Appointment** (`/book`).
   - **Step 1**: System asks *"Who is this appointment for?"* with selectable cards for **Myself**, all saved family members, and **Add New Family Member**. Select **Ramesh (Father)**.
   - **Step 2**: Select Medical Department (e.g., **General Medicine**). A persistent banner clearly displays: `Booking appointment for: Ramesh (Father)`.
   - **Step 3**: Select Doctor (e.g., **Dr. Priya Sharma**).
   - **Step 4**: Select Date (**25 November**) and Available Time Slot (**10:30 AM**).
   - **Step 5**: Review Summary and click **Confirm Appointment**.
5. **Confirmation & Receipt**: View the booking confirmation receipt showing the beneficiary `Ramesh (Father)`, booked by `Ramesh Kumar (Main Account Holder)`, with consultation details and simulated SMS delivery notice.
6. **Family Member Notification (Simulated SMS)**:
   - Sent to registered mobile: `+91 9876543210`.
   - Content: `"Hello Ramesh, an appointment has been booked for you with Dr. Priya Sharma in General Medicine on 25 November at 10:30 AM."`
   - Stored in the SQLite database and viewable under **🔔 Notifications & Messages** (`/notifications?filter=sms`).
7. **Rescheduling & Cancellation Updates**:
   - Rescheduling to 11:00 AM on 25 November dispatches:
     `"Hello Ramesh, your appointment with Dr. Priya Sharma has been rescheduled to 11:00 AM on 25 November."`
   - Cancellation dispatches:
     `"Hello Ramesh, your appointment with Dr. Priya Sharma scheduled for 11:00 AM on 25 November has been cancelled."`
8. **Separate Appointment Records**:
   - On **My Appointments** (`/appointments`), filter appointments by **All Appointments**, **My Appointments**, or **Family Appointments**, or filter by individual member chips.

### Running the Demonstration Tests
```bash
# Run the complete demonstration workflow verification
python test_family_demo_workflow.py

# Run the dedicated family and language test suite
python test_family_and_language.py

# Run the complete 14-test system test suite
python run_tests.py
```

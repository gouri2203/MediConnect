import unittest
import os
import sqlite3
from datetime import datetime, timedelta
from app import app
from database import get_db, init_db
from notification_service import (
    format_notif_date,
    format_notif_time,
    dispatch_family_member_booking_sms,
    dispatch_family_member_reschedule_sms,
    dispatch_family_member_cancellation_sms
)

class TestFamilyAndLanguageFeatures(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        init_db()

    def setUp(self):
        self.client = app.test_client()
        self.app_context = app.app_context()
        self.app_context.push()

    def tearDown(self):
        self.app_context.pop()

    def login_user(self, email="ramesh@example.com", password="Demo@123", lang="en"):
        self.client.get("/logout", follow_redirects=True)
        res = self.client.post("/login", data={
            "email": email,
            "password": password
        }, follow_redirects=True)
        if lang:
            self.client.get(f"/set-language/{lang}", follow_redirects=True)
        return res

    # =========================================================================
    # 1. LANGUAGE SELECTION DROPDOWN TESTS
    # =========================================================================
    def test_01_language_dropdown_rendered(self):
        """Test navbar contains compact dropdown with only active language visible and dropdown menu with all options."""
        res = self.client.get("/?lang=en")
        self.assertEqual(res.status_code, 200)
        
        # Verify compact dropdown button format: EN | English ▼
        html = res.data.decode('utf-8')
        self.assertIn('lang-dropdown-wrapper', html)
        self.assertIn('lang-dropdown-btn', html)
        self.assertIn('EN | English', html)
        
        # Verify languages are in the dropdown
        self.assertIn('ಕನ್ನಡ (Kannada)', html)
        self.assertIn('हिंदी (Hindi)', html)
        self.assertIn('தமிழ் (Tamil)', html)
        self.assertIn('മലയാളം (Malayalam)', html)

    def test_02_language_switching_and_persistence(self):
        """Test switching language updates active button immediately and persists across pages."""
        # Switch to Kannada
        res_kn = self.client.get("/set-language/kn", follow_redirects=True)
        self.assertEqual(res_kn.status_code, 200)
        html_kn = res_kn.data.decode('utf-8')
        self.assertIn('KN | ಕನ್ನಡ', html_kn)

        # Switch to Tamil
        res_ta = self.client.get("/set-language/ta", follow_redirects=True)
        self.assertEqual(res_ta.status_code, 200)
        html_ta = res_ta.data.decode('utf-8')
        self.assertIn('TA | தமிழ்', html_ta)

        # Navigate to another page (e.g. /doctors), Tamil should persist
        res_doc = self.client.get("/doctors", follow_redirects=True)
        self.assertEqual(res_doc.status_code, 200)
        html_doc = res_doc.data.decode('utf-8')
        self.assertIn('TA | தமிழ்', html_doc)

        # Switch back to English
        res_en = self.client.get("/set-language/en", follow_redirects=True)
        self.assertEqual(res_en.status_code, 200)
        html_en = res_en.data.decode('utf-8')
        self.assertIn('EN | English', html_en)

    # =========================================================================
    # 2. FAMILY MEMBER CRUD TESTS
    # =========================================================================
    def test_03_family_members_list_and_seed_data(self):
        """Test /family page lists demo members (Lakshmi, Ramesh, Ananya) with cards."""
        self.login_user("ramesh@example.com")
        res = self.client.get("/family")
        self.assertEqual(res.status_code, 200)
        html = res.data.decode('utf-8')

        # Check demo members
        self.assertIn("Lakshmi", html)
        self.assertIn("Mother", html)
        self.assertIn("Ramesh", html)
        self.assertIn("Father", html)
        self.assertIn("Ananya", html)
        self.assertIn("Sister", html)

    def test_04_add_edit_delete_family_member(self):
        """Test adding, editing, and deleting a family member in the database."""
        self.login_user("ramesh@example.com")
        
        # 1. Add Family Member
        res_add = self.client.post("/family/add", data={
            "full_name": "Kiran Kumar",
            "relationship": "Brother",
            "mobile_number": "+91 9123456789",
            "age": 28,
            "gender": "Male"
        }, follow_redirects=True)
        self.assertEqual(res_add.status_code, 200)

        # Verify in database
        with get_db() as conn:
            cursor = conn.cursor()
            cursor.execute("SELECT * FROM family_members WHERE full_name = 'Kiran Kumar'")
            member = cursor.fetchone()
            self.assertIsNotNone(member)
            self.assertEqual(member["relationship"], "Brother")
            self.assertEqual(member["mobile_number"], "+91 9123456789")
            self.assertEqual(member["age"], 28)
            member_id = member["id"]

        # 2. Edit Family Member
        res_edit = self.client.post(f"/family/edit/{member_id}", data={
            "full_name": "Kiran Kumar",
            "relationship": "Brother",
            "mobile_number": "+91 9888888888",
            "age": 29,
            "gender": "Male"
        }, follow_redirects=True)
        self.assertEqual(res_edit.status_code, 200)

        with get_db() as conn:
            cursor = conn.cursor()
            cursor.execute("SELECT * FROM family_members WHERE id = ?", (member_id,))
            updated = cursor.fetchone()
            self.assertEqual(updated["mobile_number"], "+91 9888888888")
            self.assertEqual(updated["age"], 29)

        # 3. Delete Family Member
        res_del = self.client.post(f"/family/delete/{member_id}", follow_redirects=True)
        self.assertEqual(res_del.status_code, 200)

        with get_db() as conn:
            cursor = conn.cursor()
            cursor.execute("SELECT * FROM family_members WHERE id = ?", (member_id,))
            deleted = cursor.fetchone()
            self.assertIsNone(deleted)

    # =========================================================================
    # 3. WHO IS THIS APPOINTMENT FOR & BOOKING FOR FAMILY MEMBER
    # =========================================================================
    def test_05_who_is_this_appointment_for_selection(self):
        """Test /book and /book/<doctor_id> asks 'Who is this appointment for?' with cards."""
        self.login_user("ramesh@example.com")
        
        # Check wizard /book
        res_wiz = self.client.get("/book")
        self.assertEqual(res_wiz.status_code, 200)
        html_wiz = res_wiz.data.decode('utf-8')
        self.assertIn("Who is this appointment for?", html_wiz)
        self.assertIn("Myself", html_wiz)
        self.assertIn("Lakshmi", html_wiz)
        self.assertIn("Add New Family Member", html_wiz)

        # Check doctor booking page /book/1
        res_doc_book = self.client.get("/book/1")
        self.assertEqual(res_doc_book.status_code, 200)
        html_doc_book = res_doc_book.data.decode('utf-8')
        self.assertIn("Who is this appointment for?", html_doc_book)
        self.assertIn("Myself", html_doc_book)

    def test_06_booking_appointment_for_family_member(self):
        """Test booking appointment for Ramesh (Father) with persistent banner and SMS generation."""
        self.login_user("ramesh@example.com")

        # Find or create Father member
        with get_db() as conn:
            cursor = conn.cursor()
            cursor.execute("SELECT id FROM family_members WHERE user_id = 1 AND full_name = 'Ramesh' AND relationship = 'Father'")
            row = cursor.fetchone()
            if not row:
                cursor.execute("""
                    INSERT INTO family_members (user_id, full_name, relationship, mobile_number, age, gender)
                    VALUES (1, 'Ramesh', 'Father', '+91 9845012345', 62, 'Male')
                """)
                conn.commit()
                cursor.execute("SELECT id FROM family_members WHERE user_id = 1 AND full_name = 'Ramesh' AND relationship = 'Father'")
                row = cursor.fetchone()
            father_id = row["id"]

        test_date = (datetime.now() + timedelta(days=5)).strftime("%Y-%m-%d")
        test_time = "10:30"

        # Clear any prior booking on that slot
        with get_db() as conn:
            conn.execute("DELETE FROM appointments WHERE doctor_id = 1 AND appointment_date = ? AND appointment_time = ?", (test_date, test_time))
            conn.commit()

        # Check booking page with member_id shows banner: Booking appointment for: Ramesh (Father)
        res_page = self.client.get(f"/book/1?member_id={father_id}")
        self.assertEqual(res_page.status_code, 200)
        html_page = res_page.data.decode('utf-8')
        self.assertIn("Booking appointment for:", html_page)
        self.assertIn("Ramesh (Father)", html_page)

        # Submit booking for family member
        res_book = self.client.post("/book/1", data={
            "family_member_id": father_id,
            "target_type": "family",
            "appointment_date": test_date,
            "appointment_time": test_time,
            "reason": "Routine cardiology checkup for father"
        }, follow_redirects=True)

        self.assertEqual(res_book.status_code, 200)
        html_receipt = res_book.data.decode('utf-8')
        self.assertIn("Booking appointment for:", html_receipt)
        self.assertIn("Ramesh (Father)", html_receipt)
        self.assertIn("Family Member Notification (Simulated SMS)", html_receipt)

        # Verify DB integrity: appointment stored with family_member_id & patient_type='FAMILY'
        with get_db() as conn:
            cursor = conn.cursor()
            cursor.execute("""
                SELECT * FROM appointments 
                WHERE doctor_id = 1 AND appointment_date = ? AND appointment_time = ? AND status = 'CONFIRMED'
            """, (test_date, test_time))
            appt = cursor.fetchone()
            self.assertIsNotNone(appt)
            self.assertEqual(appt["family_member_id"], father_id)
            self.assertEqual(appt["patient_type"], "FAMILY")
            appt_id = appt["id"]

            # Verify simulated SMS notification created in database
            cursor.execute("""
                SELECT * FROM notifications 
                WHERE appointment_id = ? AND channel = 'SMS'
            """, (appt_id,))
            notif = cursor.fetchone()
            self.assertIsNotNone(notif)
            self.assertEqual(notif["recipient_name"], "Ramesh")
            self.assertIn("9876543210", notif["recipient_phone"])
            self.assertIn("Hello Ramesh, an appointment has been booked for you with Dr. Arvind Rao in Cardiology", notif["message"])
            self.assertIn("at 10:30 AM", notif["message"])

    # =========================================================================
    # 4. SEPARATE APPOINTMENT RECORDS & FILTERING
    # =========================================================================
    def test_07_my_appointments_filters_and_columns(self):
        """Test /appointments shows Patient Name, Relationship, Doctor, Department, Status, and filter options."""
        self.login_user("ramesh@example.com")
        res = self.client.get("/appointments")
        self.assertEqual(res.status_code, 200)
        html = res.data.decode('utf-8')

        # Check table columns
        self.assertIn("Patient Name", html)
        self.assertIn("Relationship", html)
        self.assertIn("Doctor", html)
        self.assertIn("Department", html)
        self.assertIn("Date", html)
        self.assertIn("Time", html)
        self.assertIn("Appointment Status", html)

        # Check filters
        self.assertIn("All Appointments", html)
        self.assertIn("My Appointments", html)
        self.assertIn("Family Appointments", html)

        # Test filter=family
        res_fam = self.client.get("/appointments?filter=family")
        self.assertEqual(res_fam.status_code, 200)

        # Test filter=self
        res_self = self.client.get("/appointments?filter=self")
        self.assertEqual(res_self.status_code, 200)

    # =========================================================================
    # 5. RESCHEDULE & CANCELLATION NOTIFICATIONS
    # =========================================================================
    def test_08_family_appointment_reschedule_notification(self):
        """Test rescheduling family appointment generates SMS notification in exact requested format."""
        self.login_user("ramesh@example.com")

        with get_db() as conn:
            cursor = conn.cursor()
            cursor.execute("SELECT id FROM family_members WHERE user_id = 1 AND full_name = 'Ramesh' AND relationship = 'Father'")
            father_id = cursor.fetchone()["id"]

        orig_date = (datetime.now() + timedelta(days=6)).strftime("%Y-%m-%d")
        new_date = (datetime.now() + timedelta(days=7)).strftime("%Y-%m-%d")

        with get_db() as conn:
            conn.execute("DELETE FROM appointments WHERE doctor_id = 1 AND appointment_date IN (?, ?)", (orig_date, new_date))
            conn.commit()

        # Book original
        self.client.post("/book/1", data={
            "family_member_id": father_id,
            "target_type": "family",
            "appointment_date": orig_date,
            "appointment_time": "10:00",
            "reason": "Initial checkup"
        }, follow_redirects=True)

        with get_db() as conn:
            cursor = conn.cursor()
            cursor.execute("SELECT id FROM appointments WHERE doctor_id = 1 AND appointment_date = ? AND status = 'CONFIRMED'", (orig_date,))
            appt_id = cursor.fetchone()["id"]

        # Reschedule to 11:00 AM on new_date
        res_reschedule = self.client.post(f"/reschedule/{appt_id}", data={
            "new_date": new_date,
            "new_time": "11:00"
        }, follow_redirects=True)
        self.assertEqual(res_reschedule.status_code, 200)

        # Verify reschedule SMS generated
        with get_db() as conn:
            cursor = conn.cursor()
            cursor.execute("""
                SELECT * FROM notifications 
                WHERE recipient_name = 'Ramesh' AND channel = 'SMS' AND message LIKE '%rescheduled%'
                ORDER BY id DESC LIMIT 1
            """)
            sms_notif = cursor.fetchone()
            self.assertIsNotNone(sms_notif)
            # Expected format: "Hello Ramesh, your appointment with Dr. Arvind Rao has been rescheduled to 11:00 AM on ..."
            self.assertIn("Hello Ramesh, your appointment with Dr. Arvind Rao has been rescheduled to 11:00 AM", sms_notif["message"])

    def test_09_family_appointment_cancellation_notification(self):
        """Test cancelling family appointment generates SMS notification in exact requested format."""
        self.login_user("ramesh@example.com")

        with get_db() as conn:
            cursor = conn.cursor()
            cursor.execute("SELECT id FROM family_members WHERE user_id = 1 AND full_name = 'Ramesh' AND relationship = 'Father'")
            father_id = cursor.fetchone()["id"]

        cancel_date = (datetime.now() + timedelta(days=8)).strftime("%Y-%m-%d")

        with get_db() as conn:
            conn.execute("DELETE FROM appointments WHERE doctor_id = 1 AND appointment_date = ?", (cancel_date,))
            conn.commit()

        # Book
        self.client.post("/book/1", data={
            "family_member_id": father_id,
            "target_type": "family",
            "appointment_date": cancel_date,
            "appointment_time": "11:00",
            "reason": "Will be cancelled"
        }, follow_redirects=True)

        with get_db() as conn:
            cursor = conn.cursor()
            cursor.execute("SELECT id FROM appointments WHERE doctor_id = 1 AND appointment_date = ? AND status = 'CONFIRMED'", (cancel_date,))
            appt_id = cursor.fetchone()["id"]

        # Cancel
        res_cancel = self.client.post(f"/cancel/{appt_id}", follow_redirects=True)
        self.assertEqual(res_cancel.status_code, 200)

        # Verify cancellation SMS generated
        with get_db() as conn:
            cursor = conn.cursor()
            cursor.execute("""
                SELECT * FROM notifications 
                WHERE recipient_name = 'Ramesh' AND channel = 'SMS' AND message LIKE '%cancelled%'
                ORDER BY id DESC LIMIT 1
            """)
            sms_notif = cursor.fetchone()
            self.assertIsNotNone(sms_notif)
            # Expected format: "Hello Ramesh, your appointment with Dr. Arvind Rao scheduled for 11:00 AM on ... has been cancelled."
            self.assertIn("Hello Ramesh, your appointment with Dr. Arvind Rao scheduled for 11:00 AM", sms_notif["message"])
            self.assertIn("has been cancelled.", sms_notif["message"])

    # =========================================================================
    # 6. NOTIFICATIONS SECTION
    # =========================================================================
    def test_10_notifications_page_with_sms_messages(self):
        """Test /notifications page displays simulated SMS messages with badge, phone, and content."""
        self.login_user("ramesh@example.com")
        res = self.client.get("/notifications?filter=sms")
        self.assertEqual(res.status_code, 200)
        html = res.data.decode('utf-8')

        self.assertIn("SIMULATED SMS", html)
        self.assertIn("SMS Message Text", html)

if __name__ == "__main__":
    unittest.main()

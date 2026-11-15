"""
Demonstration Workflow Automated Test for MediConnect Family Member Management & Booking.
Covers Requirement 8:
Login → Family Members → Add/View Family Member → Book Appointment → Select Family Member → Select Doctor
→ Select Date and Time → Confirm Appointment → Booking Confirmation → Family Member Notification
"""

import unittest
from datetime import datetime
from app import app
from database import get_db, init_db
from seed import seed_database

class TestFamilyDemonstrationWorkflow(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        init_db()
        seed_database()

    def setUp(self):
        self.client = app.test_client()
        self.app_context = app.app_context()
        self.app_context.push()

    def tearDown(self):
        self.app_context.pop()

    def login(self, email="ramesh@example.com", password="Demo@123"):
        self.client.get("/logout", follow_redirects=True)
        res = self.client.post("/login", data={
            "email": email,
            "password": password
        }, follow_redirects=True)
        self.assertEqual(res.status_code, 200)
        return res

    def test_complete_demonstration_workflow(self):
        print("\n=======================================================")
        print("DEMONSTRATION WORKFLOW: FAMILY APPOINTMENT MANAGEMENT")
        print("=======================================================")

        # Step 1: Login
        print("\n[Step 1] Logging in as Ramesh Kumar...")
        login_res = self.login()
        self.assertIn("Dashboard", login_res.data.decode('utf-8'))
        print(" -> SUCCESS: Main user logged in.")

        # Step 2: Family Members Management Page
        print("\n[Step 2] Navigating to Family Members (/family)...")
        res_family = self.client.get("/family")
        self.assertEqual(res_family.status_code, 200)
        html_fam = res_family.data.decode('utf-8')
        
        # Verify 3 required sample family members: Lakshmi, Ramesh, Ananya
        self.assertIn("Lakshmi", html_fam)
        self.assertIn("Mother", html_fam)
        self.assertIn("Ramesh", html_fam)
        self.assertIn("Father", html_fam)
        self.assertIn("Ananya", html_fam)
        self.assertIn("Sister", html_fam)
        print(" -> SUCCESS: Sample members (Lakshmi - Mother, Ramesh - Father, Ananya - Sister) displayed as cards.")

        # Step 3: Add and Edit Family Member
        print("\n[Step 3] Adding a new family member (Kiran Kumar - Brother)...")
        res_add = self.client.post("/family/add", data={
            "full_name": "Kiran Kumar",
            "relationship": "Brother",
            "mobile_number": "9123456789",
            "age": 30,
            "gender": "Male"
        }, follow_redirects=True)
        self.assertEqual(res_add.status_code, 200)
        self.assertIn("Kiran Kumar", res_add.data.decode('utf-8'))

        with get_db() as conn:
            cursor = conn.cursor()
            cursor.execute("SELECT id FROM family_members WHERE full_name = 'Kiran Kumar'")
            kiran = cursor.fetchone()
            self.assertIsNotNone(kiran)
            kiran_id = kiran["id"]
        print(f" -> SUCCESS: Family member Kiran Kumar added (ID: {kiran_id}).")

        # Step 4: Book Appointment -> Step 1: "Who is this appointment for?"
        print("\n[Step 4] Starting Book Appointment wizard (/book)...")
        res_wizard = self.client.get("/book")
        self.assertEqual(res_wizard.status_code, 200)
        html_wiz = res_wizard.data.decode('utf-8')
        self.assertIn("Who is this appointment for?", html_wiz)
        self.assertIn("Myself", html_wiz)
        self.assertIn("Ramesh", html_wiz)
        self.assertIn("Father", html_wiz)
        self.assertIn("Add New Family Member", html_wiz)
        print(" -> SUCCESS: Step 1 'Who is this appointment for?' rendered with selectable cards.")

        # Step 5: Select Family Member: Ramesh (Father)
        with get_db() as conn:
            cursor = conn.cursor()
            cursor.execute("SELECT id FROM family_members WHERE user_id = 1 AND full_name = 'Ramesh' AND relationship = 'Father'")
            father_id = cursor.fetchone()["id"]

        print(f"\n[Step 5] Selecting Ramesh (Father) [ID: {father_id}]...")
        res_step2 = self.client.get(f"/book?target_type=family&member_id={father_id}")
        self.assertEqual(res_step2.status_code, 200)
        html_s2 = res_step2.data.decode('utf-8')
        self.assertIn("Booking appointment for:", html_s2)
        self.assertIn("Ramesh (Father)", html_s2)
        self.assertIn("Select Medical Department", html_s2)
        print(" -> SUCCESS: Ramesh selected, persistent banner shows 'Booking appointment for: Ramesh (Father)'.")

        # Step 6: Select Department: General Medicine
        print("\n[Step 6] Selecting Department: General Medicine...")
        res_step3 = self.client.get(f"/book?target_type=family&member_id={father_id}&department=General+Medicine")
        self.assertEqual(res_step3.status_code, 200)
        html_s3 = res_step3.data.decode('utf-8')
        self.assertIn("Booking appointment for:", html_s3)
        self.assertIn("Ramesh (Father)", html_s3)
        self.assertIn("Dr. Priya Sharma", html_s3)
        print(" -> SUCCESS: Department selected, Dr. Priya Sharma displayed under General Medicine.")

        # Step 7: Select Doctor & Slot: Dr. Priya Sharma on 2026-11-25 at 10:30 AM
        with get_db() as conn:
            cursor = conn.cursor()
            cursor.execute("SELECT id FROM doctors WHERE name = 'Dr. Priya Sharma'")
            priya_doc = cursor.fetchone()
            self.assertIsNotNone(priya_doc)
            priya_id = priya_doc["id"]

        demo_date = "2026-11-25"
        demo_time = "10:30"

        # Clear any prior booking on that slot
        with get_db() as conn:
            conn.execute("DELETE FROM appointments WHERE doctor_id = ? AND appointment_date = ? AND appointment_time = ?", (priya_id, demo_date, demo_time))
            conn.commit()

        print(f"\n[Step 7] Selecting slot {demo_date} at {demo_time} with Dr. Priya Sharma...")
        res_slot_page = self.client.get(f"/book/{priya_id}?target_type=family&member_id={father_id}&date={demo_date}&time={demo_time}")
        self.assertEqual(res_slot_page.status_code, 200)
        html_slot = res_slot_page.data.decode('utf-8')
        self.assertIn("Booking appointment for:", html_slot)
        self.assertIn("Ramesh (Father)", html_slot)
        self.assertIn("Dr. Priya Sharma", html_slot)
        print(" -> SUCCESS: Slot booking page shows persistent beneficiary banner and summary.")

        # Step 8: Confirm Appointment
        print("\n[Step 8] Confirming appointment...")
        res_confirm = self.client.post(f"/book/{priya_id}", data={
            "booking_target": "family",
            "family_member_id": father_id,
            "target_type": "family",
            "appointment_date": demo_date,
            "appointment_time": demo_time,
            "reason": "Routine health checkup for father"
        }, follow_redirects=True)
        self.assertEqual(res_confirm.status_code, 200)
        html_receipt = res_confirm.data.decode('utf-8')
        self.assertIn("Booking appointment for:", html_receipt)
        self.assertIn("Ramesh (Father)", html_receipt)
        self.assertIn("Dr. Priya Sharma", html_receipt)
        self.assertIn("Family Member Notification (Simulated SMS)", html_receipt)
        print(" -> SUCCESS: Booking confirmed and receipt rendered with family details.")

        # Step 9: Family Member Notification (Simulated SMS)
        print("\n[Step 9] Verifying Simulated SMS Notification in database...")
        with get_db() as conn:
            cursor = conn.cursor()
            cursor.execute("""
                SELECT a.id, a.reference_no, n.message, n.recipient_name, n.recipient_phone, n.channel
                FROM appointments a
                JOIN notifications n ON a.id = n.appointment_id
                WHERE a.doctor_id = ? AND a.appointment_date = ? AND a.appointment_time = ? AND n.channel = 'SMS'
            """, (priya_id, demo_date, demo_time))
            notif_row = cursor.fetchone()
            self.assertIsNotNone(notif_row)
            appt_id = notif_row["id"]
            sms_msg = notif_row["message"]
            print(f" -> DISPATCHED SMS: \"{sms_msg}\"")
            print(f" -> RECIPIENT: {notif_row['recipient_name']} (+91 {notif_row['recipient_phone']})")

            # Check exact expected wording:
            # "Hello Ramesh, an appointment has been booked for you with Dr. Priya Sharma in General Medicine on 25 November at 10:30 AM."
            self.assertEqual(
                sms_msg,
                "Hello Ramesh, an appointment has been booked for you with Dr. Priya Sharma in General Medicine on 25 November at 10:30 AM."
            )
        print(" -> SUCCESS: Exact booking notification message verified!")

        # Step 10: Rescheduling Notification Update
        print("\n[Step 10] Testing Rescheduling to 11:00 AM on 25 November...")
        resched_time = "11:00"
        with get_db() as conn:
            conn.execute("DELETE FROM appointments WHERE doctor_id = ? AND appointment_date = ? AND appointment_time = ?", (priya_id, demo_date, resched_time))
            conn.commit()

        res_reschedule = self.client.post(f"/reschedule/{appt_id}", data={
            "new_date": demo_date,
            "new_time": resched_time
        }, follow_redirects=True)
        self.assertEqual(res_reschedule.status_code, 200)

        with get_db() as conn:
            cursor = conn.cursor()
            cursor.execute("""
                SELECT a.id, n.message, n.recipient_name
                FROM appointments a
                JOIN notifications n ON a.id = n.appointment_id
                WHERE a.doctor_id = ? AND a.appointment_date = ? AND a.appointment_time = ? AND n.channel = 'SMS' AND n.type = 'RESCHEDULE'
            """, (priya_id, demo_date, resched_time))
            resched_notif = cursor.fetchone()
            self.assertIsNotNone(resched_notif)
            new_appt_id = resched_notif["id"]
            resched_msg = resched_notif["message"]
            print(f" -> RESCHEDULE SMS: \"{resched_msg}\"")

            # Expected: "Hello Ramesh, your appointment with Dr. Priya Sharma has been rescheduled to 11:00 AM on 25 November."
            self.assertEqual(
                resched_msg,
                "Hello Ramesh, your appointment with Dr. Priya Sharma has been rescheduled to 11:00 AM on 25 November."
            )
        print(" -> SUCCESS: Exact rescheduling notification message verified!")

        # Step 11: Cancellation Notification Update
        print("\n[Step 11] Testing Cancellation...")
        res_cancel = self.client.post(f"/cancel/{new_appt_id}", follow_redirects=True)
        self.assertEqual(res_cancel.status_code, 200)

        with get_db() as conn:
            cursor = conn.cursor()
            cursor.execute("""
                SELECT message, recipient_name
                FROM notifications 
                WHERE recipient_name = 'Ramesh' AND channel = 'SMS' AND type = 'CANCELLATION'
                ORDER BY id DESC LIMIT 1
            """)
            cancel_notif = cursor.fetchone()
            self.assertIsNotNone(cancel_notif)
            cancel_msg = cancel_notif["message"]
            print(f" -> CANCELLATION SMS: \"{cancel_msg}\"")

            # Expected: "Hello Ramesh, your appointment with Dr. Priya Sharma scheduled for 11:00 AM on 25 November has been cancelled."
            self.assertEqual(
                cancel_msg,
                "Hello Ramesh, your appointment with Dr. Priya Sharma scheduled for 11:00 AM on 25 November has been cancelled."
            )
        print(" -> SUCCESS: Exact cancellation notification message verified!")

        # Step 12: Separate Appointment Records in My Appointments
        print("\n[Step 12] Checking My Appointments filtering...")
        res_appts = self.client.get("/appointments")
        self.assertEqual(res_appts.status_code, 200)
        html_appts = res_appts.data.decode('utf-8')
        self.assertIn("All Appointments", html_appts)
        self.assertIn("My Appointments", html_appts)
        self.assertIn("Family Appointments", html_appts)
        self.assertIn("Patient Name", html_appts)
        self.assertIn("Relationship", html_appts)
        self.assertIn("Doctor", html_appts)
        self.assertIn("Department", html_appts)
        self.assertIn("Appointment Status", html_appts)
        print(" -> SUCCESS: Appointments table columns and filter buttons verified.")

        # Cleanup test member Kiran
        with get_db() as conn:
            conn.execute("DELETE FROM family_members WHERE id = ?", (kiran_id,))
            conn.commit()

        print("\n=======================================================")
        print("ALL DEMONSTRATION WORKFLOW STEPS PASSED SUCCESSFULLY!")
        print("=======================================================\n")

if __name__ == "__main__":
    unittest.main()

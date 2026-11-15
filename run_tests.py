import os
import unittest
import threading
import time
from datetime import datetime, timedelta

from app import app, get_current_ist_datetime, get_smart_reschedule_suggestions
from database import get_db, init_db
from seed import seed_database
from config import IST, DAILY_TIME_SLOTS, DATABASE_PATH

class MediConnectSystemTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        """Configure app for testing and ensure a clean, freshly seeded database."""
        app.config['TESTING'] = True
        app.config['WTF_CSRF_ENABLED'] = False
        if os.path.exists(DATABASE_PATH):
            try:
                os.remove(DATABASE_PATH)
            except Exception:
                pass
        init_db()
        seed_database()

    def setUp(self):
        self.client = app.test_client()
        self.now = get_current_ist_datetime()
        # Dates well in future within 14-day booking window
        self.target_date_1 = (self.now + timedelta(days=3)).strftime("%Y-%m-%d")
        self.target_date_2 = (self.now + timedelta(days=4)).strftime("%Y-%m-%d")
        self.target_date_3 = (self.now + timedelta(days=5)).strftime("%Y-%m-%d")
        self.target_date_4 = (self.now + timedelta(days=6)).strftime("%Y-%m-%d")

    def login_user(self, email, password="Demo@123", lang="en"):
        self.client.get('/logout', follow_redirects=True)
        res = self.client.post('/login', data={
            'email': email,
            'password': password
        }, follow_redirects=True)
        if lang:
            self.client.get(f'/set-language/{lang}', follow_redirects=True)
        return res

    def logout_user(self):
        return self.client.get('/logout', follow_redirects=True)

    # ------------------------------------------------------------------------
    # TEST 1: Book a free slot
    # ------------------------------------------------------------------------
    def test_01_book_free_slot(self):
        """Objective 1: Easy Booking - Book an available slot successfully."""
        print("\n[TEST 1] Testing: Book a free slot...")
        self.login_user('ramesh@example.com', lang='en')

        slot_time = "14:00"
        response = self.client.post('/book/1', data={
            'patient_id': 1,
            'appointment_date': self.target_date_1,
            'appointment_time': slot_time,
            'reason': 'Routine Health Screening'
        }, follow_redirects=False)

        self.assertEqual(response.status_code, 302, "Booking should redirect to confirmation on success")
        self.assertIn('/confirmation/', response.headers['Location'])

        # Verify record in database
        with get_db() as conn:
            cursor = conn.cursor()
            cursor.execute("""
                SELECT * FROM appointments 
                WHERE doctor_id = 1 AND appointment_date = ? AND appointment_time = ? AND status = 'CONFIRMED'
            """, (self.target_date_1, slot_time))
            appt = cursor.fetchone()
            self.assertIsNotNone(appt, "Appointment must exist in DB with status CONFIRMED")
            self.assertEqual(appt['patient_id'], 1)

        print("  -> SUCCESS: Slot booked and confirmed in database.")

    # ------------------------------------------------------------------------
    # TEST 2: Book an occupied slot (must be rejected)
    # ------------------------------------------------------------------------
    def test_02_book_occupied_slot_rejected(self):
        """Objective 3: No Double Booking - Attempting to book an already occupied slot is rejected."""
        print("\n[TEST 2] Testing: Book an occupied slot (must be rejected)...")
        self.login_user('suresh@example.com', lang='en')

        # Slot was booked in Test 1: Doctor 1, target_date_1, 14:00
        slot_time = "14:00"
        response = self.client.post('/book/1', data={
            'patient_id': 3,
            'appointment_date': self.target_date_1,
            'appointment_time': slot_time,
            'reason': 'Attempt duplicate booking'
        }, follow_redirects=True)

        self.assertIn(b'already occupied', response.data, "Should display slot occupied warning")

        # Verify no second CONFIRMED appointment exists
        with get_db() as conn:
            cursor = conn.cursor()
            cursor.execute("""
                SELECT COUNT(*) FROM appointments 
                WHERE doctor_id = 1 AND appointment_date = ? AND appointment_time = ? AND status = 'CONFIRMED'
            """, (self.target_date_1, slot_time))
            count = cursor.fetchone()[0]
            self.assertEqual(count, 1, "Exactly one confirmed booking must exist; duplicate was rejected.")

        print("  -> SUCCESS: Occupied slot booking rejected; double booking prevented.")

    # ------------------------------------------------------------------------
    # TEST 3: Smart reschedule suggestions
    # ------------------------------------------------------------------------
    def test_03_smart_reschedule_suggestions(self):
        """Objective 2: Smart Rescheduling - Automated recommendations for next nearest available slots."""
        print("\n[TEST 3] Testing: Smart reschedule suggestions...")
        suggestions = get_smart_reschedule_suggestions(doctor_id=1, limit=5)

        self.assertGreaterEqual(len(suggestions), 1, "Should return smart suggestions")
        for sug in suggestions:
            self.assertIn('date', sug)
            self.assertIn('time', sug)
            self.assertIn(sug['time'], DAILY_TIME_SLOTS)

        # Check API endpoint
        res = self.client.get('/api/smart-suggestions/1')
        self.assertEqual(res.status_code, 200)
        data = res.get_json()
        self.assertIn('suggestions', data)
        self.assertGreaterEqual(len(data['suggestions']), 1)

        print(f"  -> SUCCESS: Smart suggestions returned {len(suggestions)} valid future slots.")

    # ------------------------------------------------------------------------
    # TEST 4: Cancel and confirm slot is available again (Slot Recovery)
    # ------------------------------------------------------------------------
    def test_04_cancel_and_slot_recovery(self):
        """Objective 4: Slot Recovery - Cancelling releases slot and allows re-booking."""
        print("\n[TEST 4] Testing: Cancel and confirm slot is available again (Slot Recovery)...")
        self.login_user('ramesh@example.com', lang='en')

        slot_time = "15:00"
        # 1. Book slot
        self.client.post('/book/1', data={
            'patient_id': 1,
            'appointment_date': self.target_date_2,
            'appointment_time': slot_time,
            'reason': 'Cardio Checkup'
        }, follow_redirects=True)

        with get_db() as conn:
            cursor = conn.cursor()
            cursor.execute("""
                SELECT id FROM appointments 
                WHERE doctor_id = 1 AND appointment_date = ? AND appointment_time = ? AND status = 'CONFIRMED'
            """, (self.target_date_2, slot_time))
            appt_id = cursor.fetchone()['id']

        # 2. Cancel appointment
        cancel_res = self.client.post(f'/appointments/cancel/{appt_id}', follow_redirects=True)
        self.assertIn(b'cancelled', cancel_res.data.lower(), "Should show cancellation success")

        # Verify DB status is CANCELLED
        with get_db() as conn:
            cursor = conn.cursor()
            cursor.execute("SELECT status FROM appointments WHERE id = ?", (appt_id,))
            status = cursor.fetchone()['status']
            self.assertEqual(status, 'CANCELLED')

        # 3. Re-book the EXACT same slot by another patient (Suresh)
        self.login_user('suresh@example.com', lang='en')
        rebook_res = self.client.post('/book/1', data={
            'patient_id': 3,
            'appointment_date': self.target_date_2,
            'appointment_time': slot_time,
            'reason': 'Re-booking released slot'
        }, follow_redirects=False)

        self.assertEqual(rebook_res.status_code, 302, "Slot must be available again and re-bookable!")
        print("  -> SUCCESS: Cancelled appointment released slot and was successfully re-booked.")

    # ------------------------------------------------------------------------
    # TEST 5: Failed reschedule keeps old slot intact
    # ------------------------------------------------------------------------
    def test_05_failed_reschedule_keeps_old_slot(self):
        """Objective 4: Slot Recovery - If reschedule fails, original slot remains untouched."""
        print("\n[TEST 5] Testing: Failed reschedule keeps old slot intact...")

        # Clean doctor 3 on target_date_3
        with get_db() as conn:
            conn.execute("DELETE FROM appointments WHERE doctor_id = 3 AND appointment_date = ?", (self.target_date_3,))

        # Book Slot A (Doctor 3, target_date_3, 10:00) for Ramesh
        self.login_user('ramesh@example.com', lang='en')
        self.client.post('/book/3', data={
            'patient_id': 1,
            'appointment_date': self.target_date_3,
            'appointment_time': '10:00',
            'reason': 'Original Slot A'
        }, follow_redirects=True)

        with get_db() as conn:
            cursor = conn.cursor()
            cursor.execute("""
                SELECT id FROM appointments 
                WHERE doctor_id = 3 AND appointment_date = ? AND appointment_time = '10:00' AND status = 'CONFIRMED'
            """, (self.target_date_3,))
            slot_a_id = cursor.fetchone()['id']

        # Book Slot B (Doctor 3, target_date_3, 11:00) by Suresh
        self.login_user('suresh@example.com', lang='en')
        self.client.post('/book/3', data={
            'patient_id': 3,
            'appointment_date': self.target_date_3,
            'appointment_time': '11:00',
            'reason': 'Occupied Slot B'
        }, follow_redirects=True)

        # Now Ramesh attempts to reschedule Slot A into Slot B (already occupied!)
        self.login_user('ramesh@example.com', lang='en')
        reschedule_res = self.client.post(f'/reschedule/{slot_a_id}', data={
            'new_date': self.target_date_3,
            'new_time': '11:00'
        }, follow_redirects=True)

        # Flash message in English should contain "Reschedule failed"
        self.assertIn(b'Reschedule failed', reschedule_res.data, "Should notify user reschedule failed")

        # Verify Slot A is STILL 'CONFIRMED'
        with get_db() as conn:
            cursor = conn.cursor()
            cursor.execute("SELECT status FROM appointments WHERE id = ?", (slot_a_id,))
            status = cursor.fetchone()['status']
            self.assertEqual(status, 'CONFIRMED', "Original booking MUST remain CONFIRMED when reschedule fails!")

        print("  -> SUCCESS: Failed reschedule safely rolled back; old slot untouched.")

    # ------------------------------------------------------------------------
    # TEST 6: Family invite, accept, revoke and permissions
    # ------------------------------------------------------------------------
    def test_06_family_workflow(self):
        """Objective 5: Family Coordination - Invite, accept, book for member, and revoke."""
        print("\n[TEST 6] Testing: Family invite, accept, revoke and permissions...")

        # Clean existing links between Suresh (id=3) and Ramesh (id=1)
        with get_db() as conn:
            conn.execute("DELETE FROM family_links WHERE (sender_id = 3 AND receiver_id = 1) OR (sender_id = 1 AND receiver_id = 3)")

        # Login as Suresh (id=3) and invite Ramesh (id=1)
        self.login_user('suresh@example.com', lang='en')

        # Send invite
        inv_res = self.client.post('/family/invite', data={
            'contact': 'ramesh@example.com',
            'relationship': 'Brother'
        }, follow_redirects=True)
        self.assertIn(b'invitation sent', inv_res.data.lower())

        with get_db() as conn:
            cursor = conn.cursor()
            cursor.execute("""
                SELECT id, status FROM family_links 
                WHERE sender_id = 3 AND receiver_id = 1
            """)
            link = cursor.fetchone()
            self.assertIsNotNone(link)
            self.assertEqual(link['status'], 'PENDING')
            link_id = link['id']

        # Ramesh logs in and accepts
        self.login_user('ramesh@example.com', lang='en')
        accept_res = self.client.post(f'/family/respond/{link_id}', data={
            'action': 'accept'
        }, follow_redirects=True)
        self.assertIn(b'accepted', accept_res.data.lower())

        # Verify active link
        with get_db() as conn:
            cursor = conn.cursor()
            cursor.execute("SELECT status FROM family_links WHERE id = ?", (link_id,))
            self.assertEqual(cursor.fetchone()['status'], 'ACCEPTED')

        # Clean target_date_4 slot for doctor 2
        with get_db() as conn:
            conn.execute("DELETE FROM appointments WHERE doctor_id = 2 AND appointment_date = ? AND appointment_time = '16:00'", (self.target_date_4,))

        # Now Ramesh books an appointment on behalf of Suresh (patient_id=3)
        book_res = self.client.post('/book/2', data={
            'patient_id': 3,
            'appointment_date': self.target_date_4,
            'appointment_time': '16:00',
            'reason': 'Dermatology consultation for brother'
        }, follow_redirects=False)
        self.assertEqual(book_res.status_code, 302, "Approved family member can book for member")

        # Now Suresh revokes access
        self.login_user('suresh@example.com', lang='en')
        revoke_res = self.client.post(f'/family/revoke/{link_id}', follow_redirects=True)
        self.assertIn(b'revoked', revoke_res.data.lower())

        with get_db() as conn:
            cursor = conn.cursor()
            cursor.execute("SELECT status FROM family_links WHERE id = ?", (link_id,))
            self.assertEqual(cursor.fetchone()['status'], 'REVOKED')

        print("  -> SUCCESS: Full family workflow (invite -> accept -> book for member -> revoke) passed.")

    # ------------------------------------------------------------------------
    # TEST 7: Unauthorized access attempt blocked (IDOR / URL Tampering)
    # ------------------------------------------------------------------------
    def test_07_unauthorized_access_blocked(self):
        """Objective 5: Family Security - Modifying appointment IDs in URL blocks unauthorized access."""
        print("\n[TEST 7] Testing: Unauthorized access attempt blocked...")

        # Clean up any conflicting slot
        with get_db() as conn:
            cursor = conn.cursor()
            cursor.execute("DELETE FROM appointments WHERE reference_no = 'MC-PRIVATE-TEST' OR (doctor_id = 4 AND appointment_date = ? AND appointment_time = '12:00')", (self.target_date_1,))
            cursor.execute("""
                INSERT INTO appointments (
                    reference_no, patient_id, booked_by_user_id, doctor_id, 
                    appointment_date, appointment_time, status, reason, created_at
                )
                VALUES ('MC-PRIVATE-TEST', 3, 3, 4, ?, '12:00', 'CONFIRMED', 'Private pediatric review', '2026-11-15 10:00:00')
            """, (self.target_date_1,))
            private_appt_id = cursor.lastrowid

        # Ramesh (id=1, not authorized for Suresh's private appointment) attempts view/cancel/reschedule
        self.login_user('ramesh@example.com', lang='en')

        # View receipt
        view_res = self.client.get(f'/confirmation/{private_appt_id}', follow_redirects=True)
        self.assertIn(b'Access Denied', view_res.data, "Should block unauthorized receipt viewing")

        # Cancel attempt
        cancel_res = self.client.post(f'/appointments/cancel/{private_appt_id}', follow_redirects=True)
        self.assertIn(b'Access Denied', cancel_res.data, "Should block unauthorized cancellation")

        # Reschedule attempt
        resched_res = self.client.get(f'/reschedule/{private_appt_id}', follow_redirects=True)
        self.assertIn(b'Access Denied', resched_res.data, "Should block unauthorized reschedule access")

        print("  -> SUCCESS: Unauthorized URL tampering blocked across all endpoints.")

    # ------------------------------------------------------------------------
    # TEST 8: Multilingual English / Kannada / Hindi / Telugu switching on all pages
    # ------------------------------------------------------------------------
    def test_08_multilingual_switching(self):
        """Objective 6: Multilingual - English, Kannada, Hindi, and Telugu translations across main application pages."""
        print("\n[TEST 8] Testing: English, Kannada, Hindi, and Telugu switching on all pages...")
        self.login_user('ramesh@example.com')

        pages_to_test = [
            (
                '/',
                'Smart City Healthcare',
                'ಸ್ಮಾರ್ಟ್ ನಗರ ಆರೋಗ್ಯ',
                'स्मार्ट सिटी स्वास्थ्य',
                'స్మార్ట్ సిటీ హెల్త్‌కేర్'
            ),
            (
                '/doctors',
                'Find Verified Doctors',
                'ಬೆಂಗಳೂರಿನ ಪರಿಶೀಲಿಸಿದ ವೈದ್ಯರು',
                'सत्यापित डॉक्टर',
                'ధృవీకరించబడిన వైద్యులను'
            ),
            (
                '/dashboard',
                'Patient Dashboard',
                'ರೋಗಿಯ ಡ್ಯಾಶ್‌ಬೋರ್ಡ್',
                'रोगी डैशबोर्ड',
                'రోగి డ్యాష్‌బోర్డ్'
            ),
            (
                '/appointments',
                'My Health Appointments',
                'ನನ್ನ ಆರೋಗ್ಯ ಅಪಾಯಿಂಟ್‌ಮೆಂಟ್‌ಗಳು',
                'मेरी स्वास्थ्य नियुक्तियाँ',
                'నా ఆరోగ్య అపాయింట్‌మెంట్‌లు'
            ),
            (
                '/family',
                'Family Health Coordination',
                'ಕುಟುಂಬ ಆರೋಗ್ಯ ಸಮನ್ವಯ',
                'पारिवारिक स्वास्थ्य समन्वय',
                'కుటుంబ ఆరోగ్య సమన్వయం'
            ),
            (
                '/language-settings',
                'Regional Preferences',
                'ಭಾಷಾ ಆದ್ಯತೆಗಳು',
                'क्षेत्रीय प्राथमिकताएं',
                'ప్రాంతీయ ప్రాధాన్యతలు'
            )
        ]

        for path, en_str, kn_str, hi_str, te_str in pages_to_test:
            # Test English
            res_en = self.client.get(f"{path}?lang=en")
            self.assertEqual(res_en.status_code, 200)
            self.assertIn(en_str.encode('utf-8'), res_en.data, f"Page {path} should contain English text '{en_str}'")

            # Test Kannada
            res_kn = self.client.get(f"{path}?lang=kn")
            self.assertEqual(res_kn.status_code, 200)
            self.assertIn(kn_str.encode('utf-8'), res_kn.data, f"Page {path} should contain Kannada text '{kn_str}'")

            # Test Hindi
            res_hi = self.client.get(f"{path}?lang=hi")
            self.assertEqual(res_hi.status_code, 200)
            self.assertIn(hi_str.encode('utf-8'), res_hi.data, f"Page {path} should contain Hindi text '{hi_str}'")

            # Test Telugu
            res_te = self.client.get(f"{path}?lang=te")
            self.assertEqual(res_te.status_code, 200)
            self.assertIn(te_str.encode('utf-8'), res_te.data, f"Page {path} should contain Telugu text '{te_str}'")

        print("  -> SUCCESS: Multilingual language switcher works across all pages in English, Kannada, Hindi, and Telugu.")

    # ------------------------------------------------------------------------
    # TEST 9: Two simultaneous bookings of the same slot (Concurrency test)
    # ------------------------------------------------------------------------
    def test_09_two_simultaneous_bookings_concurrency(self):
        """Objective 3: No Double Booking - Simultaneous concurrent requests: exactly one succeeds."""
        print("\n[TEST 9] Testing: Two simultaneous bookings of the same slot (Concurrency)...")

        concurrent_date = (self.now + timedelta(days=8)).strftime("%Y-%m-%d")
        concurrent_time = "16:30"
        doctor_id = 5

        # Clean slot
        with get_db() as conn:
            conn.execute("DELETE FROM appointments WHERE doctor_id = ? AND appointment_date = ? AND appointment_time = ?", (doctor_id, concurrent_date, concurrent_time))

        results = []

        def attempt_booking(user_id, user_email):
            client = app.test_client()
            with client.session_transaction() as sess:
                sess['user_id'] = user_id
                sess['lang'] = 'en'

            res = client.post(f'/book/{doctor_id}', data={
                'patient_id': user_id,
                'appointment_date': concurrent_date,
                'appointment_time': concurrent_time,
                'reason': f'Concurrent test booking by user {user_id}'
            }, follow_redirects=False)

            results.append({
                'user_id': user_id,
                'status_code': res.status_code,
                'location': res.headers.get('Location', '')
            })

        # Launch two simultaneous threads
        t1 = threading.Thread(target=attempt_booking, args=(1, 'ramesh@example.com'))
        t2 = threading.Thread(target=attempt_booking, args=(2, 'priya@example.com'))

        t1.start()
        t2.start()
        t1.join()
        t2.join()

        # Check results: Exactly one redirect (302) to confirmation, and one rejected (200)
        successes = [r for r in results if r['status_code'] == 302 and '/confirmation/' in r['location']]
        rejections = [r for r in results if r['status_code'] == 200 or '/confirmation/' not in r['location']]

        self.assertEqual(len(successes), 1, "Exactly ONE simultaneous booking must succeed!")
        self.assertEqual(len(rejections), 1, "The competing simultaneous booking must be rejected!")

        # Verify DB integrity: Exactly 1 CONFIRMED appointment in database
        with get_db() as conn:
            cursor = conn.cursor()
            cursor.execute("""
                SELECT COUNT(*) FROM appointments 
                WHERE doctor_id = ? AND appointment_date = ? AND appointment_time = ? AND status = 'CONFIRMED'
            """, (doctor_id, concurrent_date, concurrent_time))
            count = cursor.fetchone()[0]
            self.assertEqual(count, 1, "Database MUST contain exactly 1 confirmed appointment.")

        print("  -> SUCCESS: Out of 2 simultaneous requests, 1 succeeded and 1 was safely blocked without race conditions.")

    # ------------------------------------------------------------------------
    # TEST 10: Realistic Bengaluru pricing & ₹0 Free Government Doctors
    # ------------------------------------------------------------------------
    def test_10_realistic_fees_and_free_doctors(self):
        """Objective: Realistic Bengaluru fees (₹100-200 GP, ₹300-500 Specialist, <=₹800 Senior) and 3 Free doctors."""
        print("\n[TEST 10] Testing: Realistic Bengaluru pricing & Free doctors...")
        self.login_user('ramesh@example.com', lang='en')

        with get_db() as conn:
            cursor = conn.cursor()
            cursor.execute("SELECT id, name, specialization, consultation_fee FROM doctors")
            doctors = [dict(row) for row in cursor.fetchall()]

        free_doctors = [d for d in doctors if d['consultation_fee'] == 0.0]
        self.assertEqual(len(free_doctors), 3, "Exactly 3 doctors must have ₹0 consultation fee (Free)")

        for d in doctors:
            fee = d['consultation_fee']
            spec = d['specialization']
            if fee == 0.0:
                continue
            if spec == 'General Medicine':
                self.assertTrue(100.0 <= fee <= 200.0, f"General physician fee {fee} must be ₹100-200")
            elif spec in ('Cardiology', 'Neurology', 'Oncology', 'Pulmonology'):
                self.assertTrue(fee <= 800.0, f"Senior consultant fee {fee} must be at most ₹800")
            else:
                self.assertTrue(300.0 <= fee <= 500.0, f"Specialist fee {fee} must be ₹300-500")

        # Verify Doctors directory page displays 'Free' badge and 'Free' text
        res_doctors = self.client.get('/doctors?lang=en')
        self.assertEqual(res_doctors.status_code, 200)
        self.assertIn(b'Free', res_doctors.data, "Doctors list must contain 'Free' badge/text for ₹0 doctors")

        # Verify Booking Page for Free Doctor (Doctor 5 - Bowring Hospital)
        res_book_page = self.client.get('/book/5?lang=en')
        self.assertEqual(res_book_page.status_code, 200)
        self.assertIn(b'Free', res_book_page.data, "Booking page must show 'Free' badge for ₹0 doctor")

        # Book an appointment with ₹0 Free doctor
        free_date = (self.now + timedelta(days=9)).strftime("%Y-%m-%d")
        free_time = "10:30"
        with get_db() as conn:
            conn.execute("DELETE FROM appointments WHERE doctor_id = 5 AND appointment_date = ? AND appointment_time = ?", (free_date, free_time))

        book_res = self.client.post('/book/5', data={
            'patient_id': 1,
            'appointment_date': free_date,
            'appointment_time': free_time,
            'reason': 'Free government hospital consultation'
        }, follow_redirects=True)

        self.assertEqual(book_res.status_code, 200)
        self.assertIn(b'Free', book_res.data, "Confirmation receipt must display 'Free' for consultation fee")
        self.assertNotIn(b'&#8377;0', book_res.data)  # Ensure ₹0 is not shown
        self.assertNotIn(b'\xe2\x82\xb90', book_res.data)

        print("  -> SUCCESS: Realistic Bengaluru pricing verified and Free ₹0 doctors display 'Free' and book normally.")

    # ------------------------------------------------------------------------
    # TEST 11: Email confirmation with Gmail SMTP & Warning resilience
    # ------------------------------------------------------------------------
    def test_11_email_notifications_and_resilience(self):
        """Objective: Email notification via smtplib to patient on book/reschedule/cancel; resilience with warning on failure."""
        print("\n[TEST 11] Testing: Email notifications & failure resilience...")
        from unittest.mock import patch, MagicMock
        from email_service import (
            send_booking_confirmation,
            send_reschedule_confirmation,
            send_cancellation_confirmation
        )

        # 1. Test unit email dispatch with mock SMTP
        with patch('smtplib.SMTP') as mock_smtp_cls:
            mock_smtp_inst = MagicMock()
            mock_smtp_cls.return_value = mock_smtp_inst

            # Set environment credentials for test
            with patch.dict(os.environ, {'GMAIL_ADDRESS': 'clinic@gmail.com', 'GMAIL_APP_PASSWORD': 'testpassword1234'}):
                sent = send_booking_confirmation(
                    patient_email='ramesh@example.com',
                    patient_name='Ramesh Kumar',
                    doctor_name='Dr. Arvind Rao',
                    doctor_specialization='Cardiology',
                    hospital_name='Manipal Hospital',
                    hospital_address='Old Airport Road',
                    appointment_date='2026-11-20',
                    appointment_time='10:00',
                    reference_no='MC-TEST-EMAIL',
                    fee=750.0
                )
                self.assertTrue(sent)
                mock_smtp_cls.assert_called_with('smtp.gmail.com', 587, timeout=10)
                mock_smtp_inst.starttls.assert_called_once()
                mock_smtp_inst.login.assert_called_with('clinic@gmail.com', 'testpassword1234')
                mock_smtp_inst.sendmail.assert_called_once()

        # 2. Test Booking Resilience: when email fails, booking MUST succeed and show warning
        self.login_user('ramesh@example.com', lang='en')
        test_date = (self.now + timedelta(days=10)).strftime("%Y-%m-%d")
        test_time = "11:00"

        with get_db() as conn:
            conn.execute("DELETE FROM appointments WHERE doctor_id = 1 AND appointment_date = ? AND appointment_time = ?", (test_date, test_time))

        with patch('app.send_booking_confirmation', side_effect=Exception("SMTP Connection Timeout")):
            res = self.client.post('/book/1', data={
                'patient_id': 1,
                'appointment_date': test_date,
                'appointment_time': test_time,
                'reason': 'Testing email failure fallback'
            }, follow_redirects=True)

            # Booking must succeed (HTTP 200 rendered confirmation receipt)
            self.assertEqual(res.status_code, 200)
            self.assertIn(b'MC-', res.data, "Booking must still succeed even when email sending fails!")
            # Warning flash message must be shown
            self.assertIn(b'alert-warning', res.data, "Warning alert must be shown when email fails")

        print("  -> SUCCESS: Email confirmation verified and booking successfully falls back with warning if sending fails.")

    # ------------------------------------------------------------------------
    # TEST 12: Family Head Role, Separate Member Histories & Anti-IDOR Security
    # ------------------------------------------------------------------------
    def test_12_family_head_role_and_privacy_isolation(self):
        """
        Objective: Family Head Role
        - Ramesh is Head; Priya is Member; Suresh is unlinked.
        - Head sees all members, books/reschedules/cancels for any member.
        - Each member's history stays cleanly separated.
        - Shows 'Booked by: [head name]' on appointments.
        - Priya can only see her own appointments and cannot manage Ramesh's.
        - Suresh (unlinked) can NEVER see Ramesh or Priya's data (anti-IDOR).
        """
        print("\n[TEST 12] Testing: Family Head Role, Separate Histories & Privacy Isolation...")
        from database import get_db

        # 1. Verify Demo Seed Data
        with get_db() as conn:
            cursor = conn.cursor()
            cursor.execute("SELECT id, full_name, is_family_head, family_role FROM users WHERE email = 'ramesh@example.com'")
            ramesh = dict(cursor.fetchone())
            cursor.execute("SELECT id, full_name, is_family_head, family_role FROM users WHERE email = 'priya@example.com'")
            priya = dict(cursor.fetchone())
            cursor.execute("SELECT id, full_name, is_family_head, family_role FROM users WHERE email = 'suresh@example.com'")
            suresh = dict(cursor.fetchone())

            self.assertEqual(ramesh['is_family_head'], 1, "Ramesh must be family head")
            self.assertEqual(ramesh['family_role'], 'HEAD')
            self.assertEqual(priya['is_family_head'], 0, "Priya must be regular member")
            self.assertEqual(priya['family_role'], 'MEMBER')
            self.assertEqual(suresh['is_family_head'], 0, "Suresh must be regular member")

            # Check approved link between Ramesh and Priya
            cursor.execute("""
                SELECT status FROM family_links 
                WHERE (sender_id = ? AND receiver_id = ?) OR (sender_id = ? AND receiver_id = ?)
            """, (ramesh['id'], priya['id'], priya['id'], ramesh['id']))
            link = cursor.fetchone()
            self.assertIsNotNone(link, "Family link between Ramesh and Priya must exist")
            self.assertEqual(link['status'], 'ACCEPTED', "Family link must be ACCEPTED")

            # Check NO link exists for Suresh with Ramesh or Priya
            cursor.execute("""
                SELECT COUNT(*) FROM family_links 
                WHERE status = 'ACCEPTED' AND (
                    (sender_id = ? AND receiver_id = ?) OR (sender_id = ? AND receiver_id = ?) OR
                    (sender_id = ? AND receiver_id = ?) OR (sender_id = ? AND receiver_id = ?)
                )
            """, (suresh['id'], ramesh['id'], ramesh['id'], suresh['id'],
                  suresh['id'], priya['id'], priya['id'], suresh['id']))
            self.assertEqual(cursor.fetchone()[0], 0, "Suresh must have no active links with Ramesh or Priya")

        # 2. Ramesh (Head) books an appointment for Priya
        self.login_user('ramesh@example.com', lang='en')
        head_book_date = (self.now + timedelta(days=11)).strftime("%Y-%m-%d")
        head_book_time = "14:30"
        with get_db() as conn:
            conn.execute("DELETE FROM appointments WHERE doctor_id = 4 AND appointment_date = ? AND appointment_time = ?", (head_book_date, head_book_time))

        book_res = self.client.post('/book/4', data={
            'patient_id': priya['id'],
            'appointment_date': head_book_date,
            'appointment_time': head_book_time,
            'reason': 'Pediatric family consultation by Ramesh'
        }, follow_redirects=True)

        self.assertEqual(book_res.status_code, 200)
        self.assertIn(b'Booked by:', book_res.data, "Confirmation receipt must display 'Booked by:'")
        self.assertIn(b'Ramesh Kumar', book_res.data, "Must show 'Booked by: Ramesh Kumar'")

        # Verify DB record has patient_id = Priya and booked_by_user_id = Ramesh
        with get_db() as conn:
            cursor = conn.cursor()
            cursor.execute("""
                SELECT id, patient_id, booked_by_user_id, status FROM appointments 
                WHERE doctor_id = 4 AND appointment_date = ? AND appointment_time = ? AND status = 'CONFIRMED'
            """, (head_book_date, head_book_time))
            priya_appt = dict(cursor.fetchone())
            self.assertEqual(priya_appt['patient_id'], priya['id'], "Patient ID must be Priya")
            self.assertEqual(priya_appt['booked_by_user_id'], ramesh['id'], "Booked by user ID must be Ramesh")
            priya_appt_id = priya_appt['id']

        # 3. Ramesh views /appointments with Separate Member Filtering
        res_appts = self.client.get('/appointments')
        self.assertEqual(res_appts.status_code, 200)
        self.assertIn(b'Priya Kumar', res_appts.data, "Head must see Priya in family member filter")
        self.assertIn(b'Booked by:', res_appts.data, "Appointments must show 'Booked by:'")
        self.assertIn(b'Ramesh Kumar', res_appts.data)

        # Filter strictly for Priya's separate history
        res_priya_history = self.client.get(f'/appointments?patient_id={priya["id"]}')
        self.assertEqual(res_priya_history.status_code, 200)
        self.assertIn(b'Priya Kumar', res_priya_history.data)

        # 4. Ramesh reschedules Priya's appointment
        new_resched_date = (self.now + timedelta(days=12)).strftime("%Y-%m-%d")
        new_resched_time = "15:00"
        with get_db() as conn:
            conn.execute("DELETE FROM appointments WHERE doctor_id = 4 AND appointment_date = ? AND appointment_time = ?", (new_resched_date, new_resched_time))

        resched_res = self.client.post(f'/reschedule/{priya_appt_id}', data={
            'new_date': new_resched_date,
            'new_time': new_resched_time
        }, follow_redirects=True)

        self.assertEqual(resched_res.status_code, 200)
        self.assertIn(b'Booked by: Ramesh Kumar', resched_res.data, "Rescheduled appointment must show Booked by: Ramesh Kumar")

        # Verify old slot retired and new slot confirmed
        with get_db() as conn:
            cursor = conn.cursor()
            cursor.execute("SELECT status, rescheduled_to_id FROM appointments WHERE id = ?", (priya_appt_id,))
            old_row = dict(cursor.fetchone())
            self.assertEqual(old_row['status'], 'RESCHEDULED')
            new_appt_id = old_row['rescheduled_to_id']
            cursor.execute("SELECT status, patient_id, booked_by_user_id FROM appointments WHERE id = ?", (new_appt_id,))
            new_row = dict(cursor.fetchone())
            self.assertEqual(new_row['status'], 'CONFIRMED')
            self.assertEqual(new_row['patient_id'], priya['id'], "Rescheduled appointment must preserve member patient ID")
            self.assertEqual(new_row['booked_by_user_id'], ramesh['id'])

        # 5. Ramesh cancels Priya's rescheduled appointment
        cancel_res = self.client.post(f'/appointments/cancel/{new_appt_id}', follow_redirects=True)
        self.assertEqual(cancel_res.status_code, 200)
        with get_db() as conn:
            cursor = conn.cursor()
            cursor.execute("SELECT status FROM appointments WHERE id = ?", (new_appt_id,))
            self.assertEqual(cursor.fetchone()['status'], 'CANCELLED')

        # 6. Priya (Member) views her own appointments
        self.login_user('priya@example.com', lang='en')
        res_priya_view = self.client.get('/appointments')
        self.assertEqual(res_priya_view.status_code, 200)
        self.assertIn(b'Booked by:', res_priya_view.data, "Priya sees 'Booked by:' on her appointments")

        # Seed appointment 1 is Ramesh's private cardiology appointment
        with get_db() as conn:
            cursor = conn.cursor()
            cursor.execute("SELECT id FROM appointments WHERE patient_id = ? AND reference_no = 'MC-SEED-001'", (ramesh['id'],))
            ramesh_appt = cursor.fetchone()
            ramesh_appt_id = ramesh_appt['id'] if ramesh_appt else 1

        # Priya cannot see Ramesh's private appointments
        self.assertNotIn(b'MC-SEED-001', res_priya_view.data, "Member Priya must NEVER see Ramesh's appointments")

        # Priya cannot manage (view, reschedule, cancel) Ramesh's appointment
        priya_view_tamper = self.client.get(f'/confirmation/{ramesh_appt_id}', follow_redirects=True)
        self.assertIn(b'Access Denied', priya_view_tamper.data, "Member cannot view another member's receipt")
        priya_resched_tamper = self.client.get(f'/reschedule/{ramesh_appt_id}', follow_redirects=True)
        self.assertIn(b'Access Denied', priya_resched_tamper.data, "Member cannot reschedule head's appointment")
        priya_cancel_tamper = self.client.post(f'/appointments/cancel/{ramesh_appt_id}', follow_redirects=True)
        self.assertIn(b'Access Denied', priya_cancel_tamper.data, "Member cannot cancel head's appointment")

        # 7. Suresh (Unlinked user) is completely isolated
        self.login_user('suresh@example.com', lang='en')
        res_suresh_view = self.client.get('/appointments')
        self.assertEqual(res_suresh_view.status_code, 200)
        self.assertNotIn(b'MC-SEED-001', res_suresh_view.data, "Unlinked user Suresh must NEVER see Ramesh appointment")
        self.assertNotIn(b'MC-SEED-002', res_suresh_view.data, "Unlinked user Suresh must NEVER see Priya appointment")

        # Suresh URL tampering attempts blocked
        suresh_view_tamper = self.client.get(f'/confirmation/{priya_appt_id}', follow_redirects=True)
        self.assertIn(b'Access Denied', suresh_view_tamper.data)
        suresh_resched_tamper = self.client.get(f'/reschedule/{priya_appt_id}', follow_redirects=True)
        self.assertIn(b'Access Denied', suresh_resched_tamper.data)
        suresh_cancel_tamper = self.client.post(f'/appointments/cancel/{priya_appt_id}', follow_redirects=True)
        self.assertIn(b'Access Denied', suresh_cancel_tamper.data)

        # Suresh trying to book on behalf of Priya
        suresh_book_tamper = self.client.post('/book/1', data={
            'patient_id': priya['id'],
            'appointment_date': head_book_date,
            'appointment_time': '16:00',
            'reason': 'Unauthorized booking attempt by Suresh'
        }, follow_redirects=True)
        self.assertIn(b'Access Denied', suresh_book_tamper.data, "Unlinked user cannot book for another user")

        print("  -> SUCCESS: Family Head can book, reschedule, cancel for members; histories separate; isolation enforced.")

    # ------------------------------------------------------------------------
    # TEST 13: Dual In-App Notifications, Bell Badge, 4 Languages & Offline DB
    # ------------------------------------------------------------------------
    def test_13_dual_notifications_offline_in_app_and_translations(self):
        """
        Objective: Notifications
        - Notify BOTH member and head after booking, reschedule, or cancel.
        - In-app notifications stored in SQLite database (works offline).
        - Navbar bell icon with unread count badge.
        - Translations stored in all 4 languages (English, Kannada, Hindi, Telugu).
        """
        print("\n[TEST 13] Testing: Dual in-app notifications, bell icon, unread count & 4 languages...")
        from database import get_db
        from notification_service import get_unread_count, mark_all_notifications_read

        with get_db() as conn:
            cursor = conn.cursor()
            cursor.execute("SELECT id FROM users WHERE email = 'ramesh@example.com'")
            ramesh_id = cursor.fetchone()['id']
            cursor.execute("SELECT id FROM users WHERE email = 'priya@example.com'")
            priya_id = cursor.fetchone()['id']

            # Clean existing notifications for test isolation
            conn.execute("DELETE FROM notifications WHERE user_id IN (?, ?)", (ramesh_id, priya_id))

        # 1. Ramesh books for Priya -> Must notify BOTH Priya (member) and Ramesh (head)
        self.login_user('ramesh@example.com', lang='en')
        notif_date = (self.now + timedelta(days=13)).strftime("%Y-%m-%d")
        notif_time = "10:00"
        with get_db() as conn:
            conn.execute("DELETE FROM appointments WHERE doctor_id = 6 AND appointment_date = ? AND appointment_time = ?", (notif_date, notif_time))

        self.client.post('/book/6', data={
            'patient_id': priya_id,
            'appointment_date': notif_date,
            'appointment_time': notif_time,
            'reason': 'Gynecology consultation for Priya'
        }, follow_redirects=True)

        with get_db() as conn:
            cursor = conn.cursor()
            cursor.execute("SELECT id FROM appointments WHERE doctor_id = 6 AND appointment_date = ? AND appointment_time = ? AND status = 'CONFIRMED'", (notif_date, notif_time))
            appt_id = cursor.fetchone()['id']

            # Check in-app notifications in SQLite database
            cursor.execute("SELECT * FROM notifications WHERE appointment_id = ? AND type = 'BOOKING'", (appt_id,))
            notifs = [dict(row) for row in cursor.fetchall()]

            self.assertEqual(len(notifs), 2, "Booking for family member MUST notify BOTH member and head")
            user_ids_notified = {n['user_id'] for n in notifs}
            self.assertIn(priya_id, user_ids_notified, "Patient (Priya) must receive in-app notification")
            self.assertIn(ramesh_id, user_ids_notified, "Family Head (Ramesh) must receive in-app notification")

            # Check 4-language translations stored in database
            for n in notifs:
                self.assertTrue(n['title_en'] and n['message_en'], "Must have English notification text")
                self.assertTrue(n['title_kn'] and n['message_kn'], "Must have Kannada notification text")
                self.assertTrue(n['title_hi'] and n['message_hi'], "Must have Hindi notification text")
                self.assertTrue(n['title_te'] and n['message_te'], "Must have Telugu notification text")

        # 2. Reschedule -> Must notify BOTH member and head
        resched_date = (self.now + timedelta(days=13)).strftime("%Y-%m-%d")
        resched_time = "11:30"
        with get_db() as conn:
            conn.execute("DELETE FROM appointments WHERE doctor_id = 6 AND appointment_date = ? AND appointment_time = ?", (resched_date, resched_time))

        self.client.post(f'/reschedule/{appt_id}', data={
            'new_date': resched_date,
            'new_time': resched_time
        }, follow_redirects=True)

        with get_db() as conn:
            cursor = conn.cursor()
            cursor.execute("SELECT rescheduled_to_id FROM appointments WHERE id = ?", (appt_id,))
            new_appt_id = cursor.fetchone()['rescheduled_to_id']

            cursor.execute("SELECT * FROM notifications WHERE type = 'RESCHEDULE' AND appointment_id = ?", (new_appt_id,))
            resched_notifs = [dict(row) for row in cursor.fetchall()]
            self.assertEqual(len(resched_notifs), 2, "Reschedule MUST notify BOTH member and head")
            for n in resched_notifs:
                self.assertTrue(n['title_en'] and n['message_en'])
                self.assertTrue(n['title_kn'] and n['message_kn'])
                self.assertTrue(n['title_hi'] and n['message_hi'])
                self.assertTrue(n['title_te'] and n['message_te'])

        # 3. Cancel -> Must notify BOTH member and head
        self.client.post(f'/appointments/cancel/{new_appt_id}', follow_redirects=True)

        with get_db() as conn:
            cursor = conn.cursor()
            cursor.execute("SELECT * FROM notifications WHERE type = 'CANCELLATION' AND appointment_id = ?", (new_appt_id,))
            cancel_notifs = [dict(row) for row in cursor.fetchall()]
            self.assertEqual(len(cancel_notifs), 2, "Cancellation MUST notify BOTH member and head")
            for n in cancel_notifs:
                self.assertTrue(n['title_en'] and n['message_en'])
                self.assertTrue(n['title_kn'] and n['message_kn'])
                self.assertTrue(n['title_hi'] and n['message_hi'])
                self.assertTrue(n['title_te'] and n['message_te'])

        # 4. In-App Notifications Page, Bell Icon & Unread Count Badge
        self.login_user('priya@example.com', lang='en')
        unread_before = get_unread_count(priya_id)
        self.assertGreater(unread_before, 0, "Priya must have unread notifications")

        res_notif_page = self.client.get('/notifications')
        self.assertEqual(res_notif_page.status_code, 200)
        self.assertIn(b'bell-badge', res_notif_page.data, "Navbar must display unread count bell badge")
        self.assertIn(str(unread_before).encode('utf-8'), res_notif_page.data)

        # Multilingual display on notifications page
        res_kn = self.client.get('/notifications?lang=kn')
        self.assertEqual(res_kn.status_code, 200)
        self.assertIn('ದೃಢೀಕರಿಸಲಾಗಿದೆ'.encode('utf-8'), res_kn.data, "Must render Kannada notification content")

        res_hi = self.client.get('/notifications?lang=hi')
        self.assertEqual(res_hi.status_code, 200)
        self.assertIn('पुष्टि'.encode('utf-8'), res_hi.data, "Must render Hindi notification content")

        res_te = self.client.get('/notifications?lang=te')
        self.assertEqual(res_te.status_code, 200)
        self.assertIn('ధృవీకరించబడింది'.encode('utf-8'), res_te.data, "Must render Telugu notification content")

        # Mark all as read
        read_all_res = self.client.post('/notifications/read-all', follow_redirects=True)
        self.assertEqual(read_all_res.status_code, 200)
        self.assertEqual(get_unread_count(priya_id), 0, "Unread count must be 0 after marking all as read")

        print("  -> SUCCESS: Dual notifications dispatched to member & head in 4 languages; bell badge & offline storage verified.")

    # ------------------------------------------------------------------------
    # TEST 14: Gmail SMTP Test Email Page & Dual Email Sending
    # ------------------------------------------------------------------------
    def test_14_gmail_smtp_diagnostics_page_and_dual_email(self):
        """
        Objective: Email Setup Page & Dual Dispatch
        - /test-email diagnostics page renders with configuration details.
        - Exact error shown if sending fails.
        - Send confirmation email to BOTH member and head when email is configured.
        """
        print("\n[TEST 14] Testing: /test-email diagnostic page & dual email sending...")
        from unittest.mock import patch, MagicMock

        # 1. Diagnostic Page GET
        res_page = self.client.get('/test-email')
        self.assertEqual(res_page.status_code, 200)
        self.assertIn(b'SMTP Host', res_page.data)
        self.assertIn(b'smtp.gmail.com', res_page.data)
        self.assertIn(b'587', res_page.data)

        # 2. Test Email POST with missing credentials shows exact error
        res_post_unconfigured = self.client.post('/test-email', data={
            'recipient': 'recipient@example.com'
        }, follow_redirects=True)
        self.assertEqual(res_post_unconfigured.status_code, 200)
        self.assertIn(b'Gmail SMTP credentials not configured', res_post_unconfigured.data, "Must show exact error message")

        # 3. Test Email POST with configured credentials sends email via SMTP
        with patch('smtplib.SMTP') as mock_smtp_cls:
            mock_smtp = MagicMock()
            mock_smtp_cls.return_value = mock_smtp

            with patch.dict(os.environ, {'GMAIL_ADDRESS': 'test.sender@gmail.com', 'GMAIL_APP_PASSWORD': 'testpassword1234'}):
                res_post_ok = self.client.post('/test-email', data={
                    'recipient': 'verified@example.com'
                }, follow_redirects=True)

                self.assertEqual(res_post_ok.status_code, 200)
                self.assertIn(b'successfully sent to verified@example.com', res_post_ok.data)
                mock_smtp.login.assert_called_with('test.sender@gmail.com', 'testpassword1234')
                mock_smtp.sendmail.assert_called_once()

        # 4. Dual Email Dispatch: When booking for a family member, send email to BOTH member and head
        with patch('smtplib.SMTP') as mock_smtp_cls:
            mock_smtp = MagicMock()
            mock_smtp_cls.return_value = mock_smtp

            with patch.dict(os.environ, {'GMAIL_ADDRESS': 'clinic@gmail.com', 'GMAIL_APP_PASSWORD': 'apppassword1234'}):
                self.login_user('ramesh@example.com', lang='en')
                dual_date = (self.now + timedelta(days=14)).strftime("%Y-%m-%d")
                dual_time = "12:00"

                with get_db() as conn:
                    cursor = conn.cursor()
                    cursor.execute("SELECT id FROM users WHERE email = 'priya@example.com'")
                    priya_id = cursor.fetchone()['id']
                    conn.execute("DELETE FROM appointments WHERE doctor_id = 7 AND appointment_date = ? AND appointment_time = ?", (dual_date, dual_time))

                book_dual = self.client.post('/book/7', data={
                    'patient_id': priya_id,
                    'appointment_date': dual_date,
                    'appointment_time': dual_time,
                    'reason': 'Dual email dispatch verification'
                }, follow_redirects=True)

                self.assertEqual(book_dual.status_code, 200)
                # Verify sendmail was called TWICE: once for patient (Priya) and once for head (Ramesh)
                self.assertEqual(mock_smtp.sendmail.call_count, 2, "sendmail MUST be called twice: for member and head")
                recipients_contacted = [call.args[1][0] for call in mock_smtp.sendmail.call_args_list]
                self.assertIn('priya@example.com', recipients_contacted)
                self.assertIn('ramesh@example.com', recipients_contacted)

        print("  -> SUCCESS: /test-email page verified; dual emails dispatched to member and head via Gmail SMTP.")

if __name__ == '__main__':
    print("=" * 70)
    print("MEDICONNECT & SMART SCHEDULE IN CITIES - AUTOMATED TEST SUITE")
    print("=" * 70)
    unittest.main(verbosity=2)

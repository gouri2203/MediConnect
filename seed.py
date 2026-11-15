from werkzeug.security import generate_password_hash
from datetime import datetime, timedelta
from database import get_db, init_db
from config import IST

def seed_database(reset=False):
    init_db()
    with get_db() as conn:
        cursor = conn.cursor()

        # If reset requested, clear existing tables
        if reset:
            print("Resetting database tables...")
            cursor.execute("DELETE FROM appointments")
            cursor.execute("DELETE FROM notifications")
            cursor.execute("DELETE FROM family_members")
            cursor.execute("DELETE FROM family_links")
            cursor.execute("DELETE FROM doctors")
            cursor.execute("DELETE FROM hospitals")
            cursor.execute("DELETE FROM users")

        # 2. Doctors (16 specialist doctors with realistic Bengaluru pricing & 3 Free Government Hospital doctors)
        # General physician: ₹100-200 | Specialists: ₹300-500 | Senior consultants: max ₹800 | 3 Doctors ₹0 (Free)
        doctors = [
            (
                1, "Dr. Arvind Rao", "ಡಾ. ಅರವಿಂದ ರಾವ್", "Cardiology",
                "MBBS, MD (Medicine), DM (Cardiology), FACC", 18, 750.0, 4.9,
                "Senior Interventional Cardiologist specializing in coronary angioplasty and preventive heart care.",
                "ಹೃದ್ರೋಗ ತಜ್ಞರು, ಕರೊನರಿ ಆಂಜಿಯೋಪ್ಲಾಸ್ಟಿ ಮತ್ತು ತಡೆಗಟ್ಟುವ ಹೃದಯ ಆರೈಕೆಯಲ್ಲಿ 18 ವರ್ಷಗಳ ಅನುಭವ ಹೊಂದಿದ್ದಾರೆ."
            ),
            (
                2, "Dr. Soumya Hegde", "ಡಾ. ಸೌಮ್ಯ ಹೆಗಡೆ", "Dermatology",
                "MBBS, MD (Dermatology, Venereology & Leprosy)", 12, 400.0, 4.8,
                "Clinical dermatologist and cosmetic expert with vast experience in skin allergy and autoimmune disorders.",
                "ಚರ್ಮರೋಗ ಮತ್ತು ಅಲರ್ಜಿ ಚಿಕಿತ್ಸೆಯಲ್ಲಿ ಪರಿಣಿತಿ ಹೊಂದಿದ ನುರಿತ ವೈದ್ಯರು."
            ),
            (
                3, "Dr. Vikramaditya Joshi", "ಡಾ. ವಿಕ್ರಮಾದಿತ್ಯ ಜೋಶಿ", "Neurology",
                "MBBS, MD, DM (Neurology), Stroke Fellowship", 20, 800.0, 4.9,
                "Renowned neurologist focusing on stroke rehabilitation, epilepsy, and Parkinson's disease.",
                "ನರವಿಜ್ಞಾನ ತಜ್ಞರು, ಪಾರ್ಶ್ವವಾಯು, ಅಪಸ್ಮಾರ ಮತ್ತು ಪಾರ್ಕಿನ್ಸನ್ ಕಾಯಿಲೆಗಳ ಚಿಕಿತ್ಸೆಯಲ್ಲಿ ಖ್ಯಾತರು."
            ),
            (
                4, "Dr. Radhika Shenoy", "ಡಾ. ರಾಧಿಕಾ ಶೆಣೈ", "Pediatrics",
                "MBBS, DCH, DNB (Pediatrics)", 14, 350.0, 4.8,
                "Compassionate pediatrician and child immunization specialist.",
                "ಮಕ್ಕಳ ತಜ್ಞೆ, ಶಿಶು ಆರೈಕೆ ಮತ್ತು ಲಸಿಕೆ ಕಾರ್ಯಕ್ರಮಗಳಲ್ಲಿ 14 ವರ್ಷಗಳ ಅನುಭವ."
            ),
            (
                5, "Dr. Manjunath Gowda", "ಡಾ. ಮಂಜುನಾಥ ಗೌಡ", "Orthopedics",
                "MBBS, MS (Orthopedics), Joint Replacement Fellow", 16, 0.0, 4.7,
                "Senior orthopedic surgeon at Bowring Hospital providing specialized care at zero cost.",
                "ಬೌರಿಂಗ್ ಆಸ್ಪತ್ರೆಯ ನುರಿತ ಮೂಳೆ ತಜ್ಞರು, ಉಚಿತ ಸರ್ಕಾರಿ ಆರೋಗ್ಯ ಸೇವೆ ಒದಗಿಸುತ್ತಾರೆ."
            ),
            (
                6, "Dr. Priya Darshini", "ಡಾ. ಪ್ರಿಯದರ್ಶಿನಿ", "Gynecology",
                "MBBS, MS (Obstetrics & Gynecology), FICOG", 15, 450.0, 4.9,
                "Specialist in high-risk pregnancies, fetal medicine, and laparoscopic surgery.",
                "ಸ್ತ್ರೀರೋಗ ಮತ್ತು ಪ್ರಸೂತಿ ತಜ್ಞೆ, ಸುರಕ್ಷಿತ ಹೆರಿಗೆ ಮತ್ತು ಲ್ಯಾಪರೊಸ್ಕೋಪಿಕ್ ಶಸ್ತ್ರಚಿಕಿತ್ಸೆ."
            ),
            (
                7, "Dr. Anand Kulkarni", "ಡಾ. ಆನಂದ್ ಕುಲಕರ್ಣಿ", "General Medicine",
                "MBBS, MD (Internal Medicine)", 22, 150.0, 4.8,
                "Senior physician focused on diabetes management, hypertension, and infectious diseases.",
                "ಸಾಮಾನ್ಯ ವೈದ್ಯಕೀಯ ತಜ್ಞರು, ಮಧುಮೇಹ ಮತ್ತು ಅಧಿಕ ರಕ್ತದೊತ್ತಡ ಚಿಕಿತ್ಸೆಯಲ್ಲಿ 22 ವರ್ಷಗಳ ಅನುಭವ."
            ),
            (
                2, "Dr. Kavitha Rajan", "ಡಾ. ಕವಿತಾ ರಾಜನ್", "Ophthalmology",
                "MBBS, MS (Ophthalmology), Cornea Specialist", 11, 0.0, 4.7,
                "Senior ophthalmic surgeon at Victoria Hospital offering free comprehensive eye consultations.",
                "ವಿಕ್ಟೋರಿಯಾ ಆಸ್ಪತ್ರೆಯ ನೇತ್ರ ತಜ್ಞೆ, ಉಚಿತ ಕಣ್ಣಿನ ತಪಾಸಣೆ ಮತ್ತು ಶಸ್ತ್ರಚಿಕಿತ್ಸಾ ಸಮಾಲೋಚನೆ."
            ),
            (
                3, "Dr. Chethan Kumar", "ಡಾ. ಚೇತನ್ ಕುಮಾರ್", "ENT",
                "MBBS, MS (ENT, Head & Neck Surgery)", 13, 350.0, 4.8,
                "Expert in endoscopic sinus surgery, hearing loss treatments, and snoring therapy.",
                "ಕಿವಿ, ಮೂಗು ಮತ್ತು ಗಂಟಲು ತಜ್ಞರು, ಸೈನಸ್ ಮತ್ತು ಶ್ರವಣದೋಷ ಚಿಕಿತ್ಸೆ."
            ),
            (
                1, "Dr. Deepa Narayan", "ಡಾ. ದೀಪಾ ನಾರಾಯಣ್", "Oncology",
                "MBBS, MD, DM (Medical Oncology)", 17, 800.0, 4.9,
                "Leading medical oncologist with dedication to targeted chemotherapy and immunotherapy.",
                "ಕ್ಯಾನ್ಸರ್ ತಜ್ಞೆ, ಇಮ್ಯುನೊಥೆರಪಿ ಮತ್ತು ಕೀಮೋಥೆರಪಿ ಚಿಕಿತ್ಸೆ."
            ),
            (
                4, "Dr. Ranganath Bhat", "ಡಾ. ರಂಗನಾಥ ಭಟ್", "Pulmonology",
                "MBBS, MD (Pulmonary Medicine), FICP", 19, 700.0, 4.8,
                "Pulmonologist dealing with asthma, COPD, sleep apnea, and post-viral lung recovery.",
                "ಶ್ವಾಸಕೋಶ ತಜ್ಞರು, ಅಸ್ತಮಾ ಮತ್ತು ಅಲರ್ಜಿ ಸಮಸ್ಯೆಗಳಿಗೆ ಪರಿಹಾರ."
            ),
            (
                6, "Dr. Sunita Deshmukh", "ಡಾ. ಸುನೀತಾ ದೇಶಮುಖ್", "Gastroenterology",
                "MBBS, MD, DM (Gastroenterology)", 14, 450.0, 4.8,
                "Consultant gastroenterologist specializing in therapeutic endoscopy and liver health.",
                "ಜಠರ ಮತ್ತು ಯಕೃತ್ತಿನ ತಜ್ಞೆ, ಎಂಡೋಸ್ಕೋಪಿ ಚಿಕಿತ್ಸೆಯಲ್ಲಿ ನಿಪುಣರು."
            ),
            (
                2, "Dr. Harish Prasad", "ಡಾ. ಹರೀಶ್ ಪ್ರಸಾದ್", "Nephrology",
                "MBBS, MD, DM (Nephrology)", 16, 0.0, 4.7,
                "Consultant nephrologist at Victoria Hospital providing free renal care and dialysis guidance.",
                "ವಿಕ್ಟೋರಿಯಾ ಆಸ್ಪತ್ರೆಯ ಮೂತ್ರಪಿಂಡ ತಜ್ಞರು, ಉಚಿತ ಕಿಡ್ನಿ ತಪಾಸಣೆ ಮತ್ತು ಡಯಾಲಿಸಿಸ್ ಮಾರ್ಗದರ್ಶನ."
            ),
            (
                7, "Dr. Ananya Acharya", "ಡಾ. ಅನನ್ಯ ಆಚಾರ್ಯ", "Psychiatry",
                "MBBS, MD (Psychiatry)", 10, 400.0, 4.9,
                "Consultant psychiatrist treating anxiety, adult depression, ADHD, and sleep disorders.",
                "ಮನೋವೈದ್ಯೆ, ಒತ್ತಡ, ಖಿನ್ನತೆ ಮತ್ತು ನಿದ್ರಾಹೀನತೆಗೆ ಪರಿಹಾರ."
            ),
            (
                3, "Dr. Suresh Patil", "ಡಾ. ಸುರೇಶ್ ಪಾಟೀಲ್", "Endocrinology",
                "MBBS, MD, DM (Endocrinology)", 15, 450.0, 4.8,
                "Endocrinologist specializing in thyroid disorders, gestational diabetes, and obesity.",
                "ಅಂತಃಸ್ರಾವಶಾಸ್ತ್ರಜ್ಞರು, ಥೈರಾಯ್ಡ್ ಮತ್ತು ಮಧುಮೇಹ ನಿರ್ವಹಣೆ."
            ),
            (
                5, "Dr. Priya Sharma", "ಡಾ. ಪ್ರಿಯಾ ಶರ್ಮಾ", "General Medicine",
                "MBBS, MD (General Medicine)", 14, 200.0, 4.9,
                "Senior Consultant Physician in General Medicine specializing in family healthcare, adult medicine, and preventive wellness.",
                "ಹಿರಿಯ ಸಾಮಾನ್ಯ ವೈದ್ಯಕೀಯ ತಜ್ಞೆ, ಕುಟುಂಬ ಆರೋಗ್ಯ ಮತ್ತು ಆಂತರಿಕ ಔಷಧೋಪಚಾರ."
            ),
            (
                5, "Dr. Vinayaka Murthy", "ಡಾ. ವಿನಾಯಕ ಮೂರ್ತಿ", "Urology",
                "MBBS, MS, MCh (Urology)", 18, 500.0, 4.8,
                "Urologist and andrologist specialized in laser kidney stone removal and prostate care.",
                "ಮೂತ್ರಶಾಸ್ತ್ರಜ್ಞರು, ಲೇಸರ್ ಕಿಡ್ನಿ ಸ್ಟೋನ್ ನಿವಾರಣೆ ಮತ್ತು ಪ್ರಾಸ್ಟೇಟ್ ಚಿಕಿತ್ಸೆ."
            )
        ]

        # Check if already seeded
        cursor.execute("SELECT COUNT(*) FROM hospitals")
        if cursor.fetchone()[0] > 0 and not reset:
            print("Database already seeded. Updating existing records with realistic Bengaluru fees, family head, and links...")
            for doc in doctors:
                cursor.execute("SELECT id FROM doctors WHERE name = ?", (doc[1],))
                if cursor.fetchone():
                    cursor.execute("""
                        UPDATE doctors 
                        SET consultation_fee = ?, bio = ?, bio_kn = ?
                        WHERE name = ?
                    """, (doc[6], doc[8], doc[9], doc[1]))
                else:
                    cursor.execute("""
                        INSERT INTO doctors (hospital_id, name, name_kn, specialization, qualifications, experience_years, consultation_fee, rating, bio, bio_kn)
                        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """, doc)

            # Ensure Ramesh Kumar is Head of demo family, Priya and Suresh are members
            cursor.execute("UPDATE users SET is_family_head = 1, family_role = 'HEAD' WHERE email = 'ramesh@example.com'")
            cursor.execute("UPDATE users SET is_family_head = 0, family_role = 'MEMBER' WHERE email IN ('priya@example.com', 'suresh@example.com')")

            # Ensure Ramesh (head) and Priya (member) link exists and is ACCEPTED
            cursor.execute("SELECT id FROM users WHERE email = 'ramesh@example.com'")
            r_user = cursor.fetchone()
            cursor.execute("SELECT id FROM users WHERE email = 'priya@example.com'")
            p_user = cursor.fetchone()
            if r_user and p_user:
                cursor.execute("""
                    SELECT id FROM family_links 
                    WHERE (sender_id = ? AND receiver_id = ?) OR (sender_id = ? AND receiver_id = ?)
                """, (r_user[0], p_user[0], p_user[0], r_user[0]))
                existing_link = cursor.fetchone()
                now_s = datetime.now(IST).strftime("%Y-%m-%d %H:%M:%S")
                if not existing_link:
                    cursor.execute("""
                        INSERT INTO family_links (sender_id, receiver_id, relationship, status, created_at, updated_at)
                        VALUES (?, ?, 'Spouse', 'ACCEPTED', ?, ?)
                    """, (r_user[0], p_user[0], now_s, now_s))
                else:
                    cursor.execute("UPDATE family_links SET status = 'ACCEPTED' WHERE id = ?", (existing_link[0],))

            # Ensure sample family members exist for Ramesh (and Priya) for demonstration
            if r_user:
                r_id = r_user[0]
                sample_members = [
                    ("Lakshmi", "Mother", "9876543220", 58, "Female"),
                    ("Ramesh", "Father", "9876543210", 62, "Male"),
                    ("Ananya", "Sister", "9876543221", 26, "Female")
                ]
                now_s = datetime.now(IST).strftime("%Y-%m-%d %H:%M:%S")
                for name, rel, mob, age, gen in sample_members:
                    cursor.execute("SELECT id FROM family_members WHERE user_id = ? AND full_name = ?", (r_id, name))
                    if not cursor.fetchone():
                        cursor.execute("""
                            INSERT INTO family_members (user_id, full_name, relationship, mobile_number, age, gender, created_at)
                            VALUES (?, ?, ?, ?, ?, ?, ?)
                        """, (r_id, name, rel, mob, age, gen, now_s))

            print("Doctor consultation fees and family head roles updated successfully.")
            return

        print("Seeding database with premier Bengaluru healthcare data...")

        # 1. Hospitals (7 in Bengaluru)
        hospitals = [
            (
                "Manipal Hospital, Old Airport Road",
                "ಮಣಿಪಾಲ್ ಆಸ್ಪತ್ರೆ, ಹಳೆ ವಿಮಾನ ನಿಲ್ದಾಣ ರಸ್ತೆ",
                "HAL Old Airport Road",
                "Bengaluru",
                "98, HAL Old Airport Rd, Kodihalli, Bengaluru, Karnataka 560017",
                "080-2502-4444",
                "080-2502-3333"
            ),
            (
                "Victoria Hospital (BMCRI)",
                "ವಿಕ್ಟೋರಿಯಾ ಆಸ್ಪತ್ರೆ (ಬಿಎಂಸಿಆರ್‌ಐ)",
                "Fort / City Market",
                "Bengaluru",
                "Fort Road, near City Market, Kalasipalya, Bengaluru, Karnataka 560002",
                "080-2670-1150",
                "080-2670-3333"
            ),
            (
                "Aster CMI Hospital",
                "ಆಸ್ಟರ್ ಸಿಎಂಐ ಆಸ್ಪತ್ರೆ",
                "Hebbal",
                "Bengaluru",
                "No. 43/2, New Airport Road, NH 44, Sahakar Nagar, Hebbal, Bengaluru, Karnataka 560092",
                "080-4342-0100",
                "080-4342-0111"
            ),
            (
                "Fortis Hospital",
                "ಫೋರ್ಟಿಸ್ ಆಸ್ಪತ್ರೆ",
                "Bannerghatta Road",
                "Bengaluru",
                "154/9, Bannerghatta Main Rd, Opp IIM-B, Sahyadri Layout, Bengaluru, Karnataka 560076",
                "080-6621-4444",
                "080-6621-4111"
            ),
            (
                "Bowring and Lady Curzon Hospital",
                "ಬೌರಿಂಗ್ ಮತ್ತು ಲೇಡಿ ಕರ್ಜನ್ ಆಸ್ಪತ್ರೆ",
                "Shivajinagar",
                "Bengaluru",
                "Lady Curzon Rd, Tasker Town, Shivajinagar, Bengaluru, Karnataka 560001",
                "080-2559-1325",
                "080-2559-1326"
            ),
            (
                "Apollo Hospitals",
                "ಅಪೊಲೊ ಆಸ್ಪತ್ರೆಗಳು",
                "Jayanagar / Bannerghatta",
                "Bengaluru",
                "21/2, 14th Cross Rd, 7th Phase, J. P. Nagar, Bengaluru, Karnataka 560078",
                "080-2630-4050",
                "080-2630-4051"
            ),
            (
                "Manipal Hospital, Whitefield",
                "ಮಣಿಪಾಲ್ ಆಸ್ಪತ್ರೆ, ವೈಟ್‌ಫೀಲ್ಡ್",
                "Whitefield",
                "Bengaluru",
                "No. 143, 212-215, EPIP Zone, Whitefield, Bengaluru, Karnataka 560066",
                "080-6191-2222",
                "080-6191-2233"
            )
        ]

        cursor.executemany("""
            INSERT INTO hospitals (name, name_kn, area, city, address, phone, emergency_contact)
            VALUES (?, ?, ?, ?, ?, ?, ?)
        """, hospitals)

        # 2. Doctors inserted
        cursor.executemany("""
            INSERT INTO doctors (hospital_id, name, name_kn, specialization, qualifications, experience_years, consultation_fee, rating, bio, bio_kn)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, doctors)

        # 3. Demo Accounts
        # Password for all demo accounts: Demo@123
        demo_password_hash = generate_password_hash("Demo@123")
        now_str = datetime.now(IST).strftime("%Y-%m-%d %H:%M:%S")

        users = [
            ("ramesh@example.com", demo_password_hash, "Ramesh Kumar", "9876543210", "en", 1, "HEAD", now_str),
            ("priya@example.com", demo_password_hash, "Priya Kumar", "9876543211", "kn", 0, "MEMBER", now_str),
            ("suresh@example.com", demo_password_hash, "Suresh Gowda", "9876543212", "kn", 0, "MEMBER", now_str)
        ]

        cursor.executemany("""
            INSERT INTO users (email, password_hash, full_name, phone, preferred_language, is_family_head, family_role, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
        """, users)

        # 4. Family Link between Ramesh (Head) and Priya (Member) - ACCEPTED
        cursor.execute("SELECT id FROM users WHERE email = 'ramesh@example.com'")
        r_id = cursor.fetchone()[0]
        cursor.execute("SELECT id FROM users WHERE email = 'priya@example.com'")
        p_id = cursor.fetchone()[0]
        cursor.execute("""
            INSERT INTO family_links (sender_id, receiver_id, relationship, status, created_at, updated_at)
            VALUES (?, ?, 'Spouse', 'ACCEPTED', ?, ?)
        """, (r_id, p_id, now_str, now_str))

        # 4b. Sample Family Members for Ramesh
        sample_members = [
            ("Lakshmi", "Mother", "9876543220", 58, "Female"),
            ("Ramesh", "Father", "9876543210", 62, "Male"),
            ("Ananya", "Sister", "9876543221", 26, "Female")
        ]
        for name, rel, mob, age, gen in sample_members:
            cursor.execute("""
                INSERT INTO family_members (user_id, full_name, relationship, mobile_number, age, gender, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?)
            """, (r_id, name, rel, mob, age, gen, now_str))

        # 5. Seed an initial pre-booked appointment for demo testing
        # Dr. Arvind Rao (doctor_id=1), tomorrow at 10:00 AM IST
        tomorrow = (datetime.now(IST) + timedelta(days=1)).strftime("%Y-%m-%d")
        cursor.execute("""
            INSERT INTO appointments (
                reference_no, patient_id, booked_by_user_id, doctor_id, 
                appointment_date, appointment_time, status, reason, created_at
            )
            VALUES ('MC-SEED-001', 1, 1, 1, ?, '10:00', 'CONFIRMED', 'Annual Cardiovascular Routine Evaluation', ?)
        """, (tomorrow, now_str))

        # Another slot for Priya (patient_id=2) with Dr. Soumya Hegde (doctor_id=2), day after tomorrow at 11:30 AM IST
        day_after = (datetime.now(IST) + timedelta(days=2)).strftime("%Y-%m-%d")
        cursor.execute("""
            INSERT INTO appointments (
                reference_no, patient_id, booked_by_user_id, doctor_id, 
                appointment_date, appointment_time, status, reason, created_at
            )
            VALUES ('MC-SEED-002', 2, 1, 2, ?, '11:30', 'CONFIRMED', 'Skin allergy consultation (Booked by Ramesh)', ?)
        """, (day_after, now_str))

        print("Database seeded successfully with 7 hospitals, 16 doctors, 3 demo accounts, and family linkage!")

if __name__ == '__main__':
    import sys
    do_reset = '--reset' in sys.argv or '-r' in sys.argv
    seed_database(reset=do_reset)

import os
from datetime import datetime
from config import IST
from database import get_db
from email_service import (
    send_booking_confirmation,
    send_reschedule_confirmation,
    send_cancellation_confirmation,
    is_email_configured
)

def add_notification(user_id, title_en, msg_en, title_kn, msg_kn,
                     title_hi, msg_hi, title_te, msg_te,
                     notif_type='INFO', appointment_id=None):
    """
    Store an in-app notification in SQLite database with full translations in 4 languages.
    Ensures offline durability and instant multi-language rendering.
    """
    now_str = datetime.now(IST).strftime("%Y-%m-%d %H:%M:%S")
    with get_db() as conn:
        cursor = conn.cursor()
        cursor.execute("""
            INSERT INTO notifications (
                user_id, title, message,
                title_en, message_en,
                title_kn, message_kn,
                title_hi, message_hi,
                title_te, message_te,
                type, appointment_id, is_read, created_at
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 0, ?)
        """, (
            user_id, title_en, msg_en,
            title_en, msg_en,
            title_kn, msg_kn,
            title_hi, msg_hi,
            title_te, msg_te,
            notif_type, appointment_id, now_str
        ))
        return cursor.lastrowid

def get_user_notifications(user_id):
    """Fetch all notifications for user_id sorted newest first."""
    with get_db() as conn:
        cursor = conn.cursor()
        cursor.execute("""
            SELECT * FROM notifications 
            WHERE user_id = ? 
            ORDER BY created_at DESC, id DESC
        """, (user_id,))
        return [dict(row) for row in cursor.fetchall()]

def get_unread_count(user_id):
    """Get number of unread notifications for navbar bell icon badge."""
    if not user_id:
        return 0
    with get_db() as conn:
        cursor = conn.cursor()
        cursor.execute("SELECT COUNT(*) FROM notifications WHERE user_id = ? AND is_read = 0", (user_id,))
        row = cursor.fetchone()
        return row[0] if row else 0

def mark_notification_read(notification_id, user_id):
    """Mark a specific notification as read."""
    with get_db() as conn:
        conn.execute("UPDATE notifications SET is_read = 1 WHERE id = ? AND user_id = ?", (notification_id, user_id))

def mark_all_notifications_read(user_id):
    """Mark all notifications for user_id as read."""
    with get_db() as conn:
        conn.execute("UPDATE notifications SET is_read = 1 WHERE user_id = ?", (user_id,))

def get_family_head_for_patient(patient_id):
    """
    Look up if patient_id belongs to a family with an approved Head.
    Returns the user dict of the Head, or None.
    """
    with get_db() as conn:
        cursor = conn.cursor()
        cursor.execute("""
            SELECT u.* FROM users u
            JOIN family_links fl ON (
                (fl.sender_id = u.id AND fl.receiver_id = ?) OR 
                (fl.receiver_id = u.id AND fl.sender_id = ?)
            )
            WHERE fl.status = 'ACCEPTED' AND u.is_family_head = 1 AND u.id != ?
        """, (patient_id, patient_id, patient_id))
        row = cursor.fetchone()
        return dict(row) if row else None

def get_family_members_for_head(head_id):
    """
    Fetch all approved family members linked to this head.
    """
    with get_db() as conn:
        cursor = conn.cursor()
        cursor.execute("""
            SELECT u.*, fl.relationship, fl.id as link_id
            FROM family_links fl
            JOIN users u ON (
                CASE 
                    WHEN fl.sender_id = ? THEN u.id = fl.receiver_id 
                    ELSE u.id = fl.sender_id 
                END
            )
            WHERE (fl.sender_id = ? OR fl.receiver_id = ?) AND fl.status = 'ACCEPTED'
        """, (head_id, head_id, head_id))
        return [dict(row) for row in cursor.fetchall()]

def notify_booking_event(appointment_id, app_logger=None):
    """
    Notify patient and family head (if appointment is for a family member).
    Generates translated in-app notifications (EN, KN, HI, TE) and dispatches emails.
    Returns (bool, str or None): success flag and warning message if email failed.
    """
    with get_db() as conn:
        cursor = conn.cursor()
        cursor.execute("""
            SELECT a.*, d.name as doctor_name, d.specialization, d.consultation_fee,
                   h.name as hospital_name, h.area as hospital_area,
                   p.full_name as patient_name, p.email as patient_email, p.phone as patient_phone,
                   b.full_name as booked_by_name, b.email as booked_by_email, b.is_family_head as booked_by_is_head
            FROM appointments a
            JOIN doctors d ON a.doctor_id = d.id
            JOIN hospitals h ON d.hospital_id = h.id
            JOIN users p ON a.patient_id = p.id
            JOIN users b ON a.booked_by_user_id = b.id
            WHERE a.id = ?
        """, (appointment_id,))
        appt = cursor.fetchone()
        if not appt:
            return False, "Appointment not found"
        appt = dict(appt)

    patient_id = appt['patient_id']
    booked_by_id = appt['booked_by_user_id']
    doctor_name = appt['doctor_name']
    hospital_name = appt['hospital_name']
    app_date = appt['appointment_date']
    app_time = appt['appointment_time']
    ref_no = appt['reference_no']
    fee = appt.get('consultation_fee', 0.0)
    patient_name = appt['patient_name']
    booked_by_name = appt['booked_by_name']

    # Determine if there is an approved family head
    head = None
    if booked_by_id != patient_id and appt.get('booked_by_is_head'):
        head = {
            'id': booked_by_id,
            'full_name': booked_by_name,
            'email': appt['booked_by_email']
        }
    else:
        head = get_family_head_for_patient(patient_id)

    # 1. In-app notification for Patient
    by_text_en = f" by family head {booked_by_name}" if head and booked_by_id == head['id'] else ""
    by_text_kn = f" (ಕುಟುಂಬದ ಮುಖ್ಯಸ್ಥ {booked_by_name} ಅವರಿಂದ)" if head and booked_by_id == head['id'] else ""
    by_text_hi = f" (परिवार के मुखिया {booked_by_name} द्वारा)" if head and booked_by_id == head['id'] else ""
    by_text_te = f" (కుటుంబ పెద్ద {booked_by_name} ద్వారా)" if head and booked_by_id == head['id'] else ""

    patient_msg_en = f"Your appointment with {doctor_name} at {hospital_name} on {app_date} at {app_time} IST has been confirmed{by_text_en}. Ref: {ref_no}"

    add_notification(
        user_id=patient_id,
        title_en="Appointment Confirmed",
        msg_en=patient_msg_en,
        title_kn="ಅಪಾಯಿಂಟ್‌ಮೆಂಟ್ ದೃಢೀಕರಿಸಲಾಗಿದೆ",
        msg_kn=f"{doctor_name} ({hospital_name}) ಅವರೊಂದಿಗೆ {app_date} ರಂದು {app_time} IST ಕ್ಕೆ ನಿಮ್ಮ ಅಪಾಯಿಂಟ್‌ಮೆಂಟ್ ದೃಢೀಕರಿಸಲಾಗಿದೆ{by_text_kn}. ಉಲ್ಲೇಖ: {ref_no}",
        title_hi="अपॉइंटमेंट की पुष्टि हो गई",
        msg_hi=f"{doctor_name} ({hospital_name}) के साथ {app_date} को {app_time} IST पर आपका अपॉइंटमेंट पुष्ट हो गया है{by_text_hi}। संदर्भ: {ref_no}",
        title_te="అపాయింట్‌మెంట్ ధృవీకరించబడింది",
        msg_te=f"{doctor_name} ({hospital_name}) తో {app_date} న {app_time} IST కు మీ అపాయింట్‌మెంట్ ధృవీకరించబడింది{by_text_te}. రెఫరెన్స్: {ref_no}",
        notif_type="BOOKING",
        appointment_id=appointment_id
    )

    # 2. In-app notification for Family Head (if separate person)
    head_msg_en = f"Appointment for {patient_name} with {doctor_name} at {hospital_name} on {app_date} at {app_time} IST has been confirmed. Ref: {ref_no}"
    if head and head['id'] != patient_id:
        add_notification(
            user_id=head['id'],
            title_en="Family Appointment Booked",
            msg_en=head_msg_en,
            title_kn="ಕುಟುಂಬ ಸದಸ್ಯರ ಅಪಾಯಿಂಟ್‌ಮೆಂಟ್ ಬುಕ್ ಮಾಡಲಾಗಿದೆ",
            msg_kn=f"{patient_name} ಅವರಿಗಾಗಿ {doctor_name} ({hospital_name}) ಅವರೊಂದಿಗೆ {app_date} ರಂದು {app_time} IST ಕ್ಕೆ ಅಪಾಯಿಂಟ್‌ಮೆಂಟ್ ದೃಢೀಕರಿಸಲಾಗಿದೆ. ಉಲ್ಲೇಖ: {ref_no}",
            title_hi="पारिवारिक अपॉइंटमेंट बुक किया गया",
            msg_hi=f"{patient_name} के लिए {doctor_name} ({hospital_name}) के साथ {app_date} को {app_time} IST पर अपॉइंटमेंट की पुष्टि हो गई है। संदर्भ: {ref_no}",
            title_te="కుటుంబ సభ్యుని అపాయింట్‌మెంట్ బుక్ చేయబడింది",
            msg_te=f"{patient_name} కొరకు {doctor_name} ({hospital_name}) తో {app_date} న {app_time} IST కు అపాయింట్‌మెంట్ ధృవీకరించబడింది. రెఫరెన్స్: {ref_no}",
            notif_type="BOOKING",
            appointment_id=appointment_id
        )

    # 3. Email Dispatch (Patient + Head)
    mail_errors = []
    # Send to patient
    if appt.get('patient_email'):
        try:
            import sys
            _sender = getattr(sys.modules.get('app'), 'send_booking_confirmation', send_booking_confirmation)
            _sender(
                patient_email=appt['patient_email'],
                patient_name=patient_name,
                doctor_name=doctor_name,
                doctor_specialization=appt['specialization'],
                hospital_name=hospital_name,
                hospital_address=appt.get('hospital_area', ''),
                appointment_date=app_date,
                appointment_time=app_time,
                reference_no=ref_no,
                fee=fee,
                booked_by_name=booked_by_name,
                message=patient_msg_en
            )
        except Exception as e:
            if app_logger:
                app_logger.warning(f"Patient booking email failed: {e}")
            mail_errors.append(str(e))

    # Send to head
    if head and head.get('email') and head['email'] != appt.get('patient_email'):
        try:
            send_booking_confirmation(
                patient_email=head['email'],
                patient_name=f"{head['full_name']} (Family Head for {patient_name})",
                doctor_name=doctor_name,
                doctor_specialization=appt['specialization'],
                hospital_name=hospital_name,
                hospital_address=appt.get('hospital_area', ''),
                appointment_date=app_date,
                appointment_time=app_time,
                reference_no=ref_no,
                fee=fee,
                booked_by_name=booked_by_name,
                message=head_msg_en
            )
        except Exception as e:
            if app_logger:
                app_logger.warning(f"Head booking email failed: {e}")
            mail_errors.append(str(e))

    if mail_errors:
        return False, mail_errors[0]
    return True, None

def notify_reschedule_event(appointment_id, new_date, new_time, old_date, old_time, new_ref, app_logger=None):
    """
    Notify patient and family head of rescheduled appointment.
    Generates translated in-app notifications (EN, KN, HI, TE) and dispatches emails.
    Returns (bool, str or None): success flag and warning message if email failed.
    """
    with get_db() as conn:
        cursor = conn.cursor()
        cursor.execute("""
            SELECT a.*, d.name as doctor_name, d.specialization, d.consultation_fee,
                   h.name as hospital_name, h.area as hospital_area,
                   p.full_name as patient_name, p.email as patient_email,
                   b.full_name as booked_by_name
            FROM appointments a
            JOIN doctors d ON a.doctor_id = d.id
            JOIN hospitals h ON d.hospital_id = h.id
            JOIN users p ON a.patient_id = p.id
            JOIN users b ON a.booked_by_user_id = b.id
            WHERE a.id = ?
        """, (appointment_id,))
        appt = cursor.fetchone()
        if not appt:
            return False, "Appointment not found"
        appt = dict(appt)

    patient_id = appt['patient_id']
    patient_name = appt['patient_name']
    doctor_name = appt['doctor_name']
    hospital_name = appt['hospital_name']
    fee = appt.get('consultation_fee', 0.0)
    booked_by_name = appt.get('booked_by_name')

    head = get_family_head_for_patient(patient_id)

    # 1. In-app for Patient
    patient_msg_en = f"Your appointment with {doctor_name} has been rescheduled to {new_date} at {new_time} IST. Ref: {new_ref}"
    add_notification(
        user_id=patient_id,
        title_en="Appointment Rescheduled",
        msg_en=patient_msg_en,
        title_kn="ಅಪಾಯಿಂಟ್‌ಮೆಂಟ್ ಮರುನಿಗದಿಪಡಿಸಲಾಗಿದೆ",
        msg_kn=f"{doctor_name} ಅವರೊಂದಿಗಿನ ನಿಮ್ಮ ಅಪಾಯಿಂಟ್‌ಮೆಂಟ್ ಅನ್ನು {new_date} ರಂದು {new_time} IST ಗೆ ಮರುನಿಗದಿಪಡಿಸಲಾಗಿದೆ. ಉಲ್ಲೇಖ: {new_ref}",
        title_hi="अपॉइंटमेंट पुनर्निर्धारित किया गया",
        msg_hi=f"{doctor_name} के साथ आपका अपॉइंटमेंट {new_date} को {new_time} IST पर पुनर्निर्धारित किया गया है। संदर्भ: {new_ref}",
        title_te="అపాయింట్‌మెంట్ రీషెడ్యూల్ చేయబడింది",
        msg_te=f"{doctor_name} తో మీ అపాయింట్‌మెంట్ {new_date} న {new_time} IST కు రీషెడ్యూల్ చేయబడింది. రెఫరెన్స్: {new_ref}",
        notif_type="RESCHEDULE",
        appointment_id=appointment_id
    )

    # 2. In-app for Head
    head_msg_en = f"Appointment for {patient_name} with {doctor_name} has been rescheduled to {new_date} at {new_time} IST. Ref: {new_ref}"
    if head and head['id'] != patient_id:
        add_notification(
            user_id=head['id'],
            title_en="Family Appointment Rescheduled",
            msg_en=head_msg_en,
            title_kn="ಕುಟುಂಬ ಸದಸ್ಯರ ಅಪಾಯಿಂಟ್‌ಮೆಂಟ್ ಮರುನಿಗದಿಪಡಿಸಲಾಗಿದೆ",
            msg_kn=f"{patient_name} ಅವರಿಗಾಗಿ {doctor_name} ಅವರೊಂದಿಗಿನ ಅಪಾಯಿಂಟ್‌ಮೆಂಟ್ ಅನ್ನು {new_date} ರಂದು {new_time} IST ಗೆ ಮರುನಿಗದಿಪಡಿಸಲಾಗಿದೆ. ಉಲ್ಲೇಖ: {new_ref}",
            title_hi="परिवार के सदस्य का अपॉइंटमेंट पुनर्निर्धारित किया गया",
            msg_hi=f"{patient_name} के लिए {doctor_name} के साथ अपॉइंटमेंट {new_date} को {new_time} IST पर पुनर्निर्धारित किया गया है। संदर्भ: {new_ref}",
            title_te="కుటుంబ సభ్యుని అపాయింట్‌మెంట్ రీషెడ్యూల్ చేయబడింది",
            msg_te=f"{patient_name} కొరకు {doctor_name} తో అపాయింట్‌మెంట్ {new_date} న {new_time} IST కు రీషెడ్యూల్ చేయబడింది. రెఫరెన్స్: {new_ref}",
            notif_type="RESCHEDULE",
            appointment_id=appointment_id
        )

    # 3. Email Dispatch (Patient + Head)
    mail_errors = []
    if appt.get('patient_email'):
        try:
            send_reschedule_confirmation(
                patient_email=appt['patient_email'],
                patient_name=patient_name,
                doctor_name=doctor_name,
                doctor_specialization=appt['specialization'],
                hospital_name=hospital_name,
                hospital_address=appt.get('hospital_area', ''),
                new_date=new_date,
                new_time=new_time,
                old_date=old_date,
                old_time=old_time,
                reference_no=new_ref,
                fee=fee,
                booked_by_name=booked_by_name,
                message=patient_msg_en
            )
        except Exception as e:
            if app_logger:
                app_logger.warning(f"Patient reschedule email failed: {e}")
            mail_errors.append(str(e))

    if head and head.get('email') and head['email'] != appt.get('patient_email'):
        try:
            send_reschedule_confirmation(
                patient_email=head['email'],
                patient_name=f"{head['full_name']} (Family Head for {patient_name})",
                doctor_name=doctor_name,
                doctor_specialization=appt['specialization'],
                hospital_name=hospital_name,
                hospital_address=appt.get('hospital_area', ''),
                new_date=new_date,
                new_time=new_time,
                old_date=old_date,
                old_time=old_time,
                reference_no=new_ref,
                fee=fee,
                booked_by_name=booked_by_name,
                message=head_msg_en
            )
        except Exception as e:
            if app_logger:
                app_logger.warning(f"Head reschedule email failed: {e}")
            mail_errors.append(str(e))

    if mail_errors:
        return False, mail_errors[0]
    return True, None

def notify_cancellation_event(cancelled_data, app_logger=None):
    """
    Notify patient and family head of cancelled appointment.
    Generates translated in-app notifications (EN, KN, HI, TE) and dispatches emails.
    Returns (bool, str or None): success flag and warning message if email failed.
    """
    patient_id = cancelled_data['patient_id']
    patient_name = cancelled_data['patient_name']
    doctor_name = cancelled_data['doctor_name']
    hospital_name = cancelled_data['hospital_name']
    app_date = cancelled_data['appointment_date']
    app_time = cancelled_data['appointment_time']
    ref_no = cancelled_data['reference_no']
    appointment_id = cancelled_data.get('id')

    head = get_family_head_for_patient(patient_id)

    # 1. In-app for Patient
    patient_msg_en = f"Your appointment with {doctor_name} on {app_date} at {app_time} IST has been cancelled. Ref: {ref_no}"
    add_notification(
        user_id=patient_id,
        title_en="Appointment Cancelled",
        msg_en=patient_msg_en,
        title_kn="ಅಪಾಯಿಂಟ್‌ಮೆಂಟ್ ರದ್ದುಗೊಳಿಸಲಾಗಿದೆ",
        msg_kn=f"{doctor_name} ಅವರೊಂದಿಗಿನ ನಿಮ್ಮ ಅಪಾಯಿಂಟ್‌ಮೆಂಟ್ ({app_date} ರಂದು {app_time} IST) ರದ್ದುಗೊಂಡಿದೆ. ಉಲ್ಲೇಖ: {ref_no}",
        title_hi="अपॉइंटमेंट रद्द कर दिया गया",
        msg_hi=f"{doctor_name} के साथ आपका अपॉइंटमेंट ({app_date} को {app_time} IST) रद्द कर दिया गया है। संदर्भ: {ref_no}",
        title_te="అపాయింట్‌మెంట్ రద్దు చేయబడింది",
        msg_te=f"{doctor_name} తో మీ అపాయింట్‌మెంట్ ({app_date} న {app_time} IST) రద్దు చేయబడింది. రెఫరెన్స్: {ref_no}",
        notif_type="CANCELLATION",
        appointment_id=appointment_id
    )

    # 2. In-app for Head
    head_msg_en = f"Appointment for {patient_name} with {doctor_name} on {app_date} at {app_time} IST has been cancelled. Ref: {ref_no}"
    if head and head['id'] != patient_id:
        add_notification(
            user_id=head['id'],
            title_en="Family Appointment Cancelled",
            msg_en=head_msg_en,
            title_kn="ಕುಟುಂಬ ಸದಸ್ಯರ ಅಪಾಯಿಂಟ್‌ಮೆಂಟ್ ರದ್ದುಗೊಳಿಸಲಾಗಿದೆ",
            msg_kn=f"{patient_name} ಅವರಿಗಾಗಿ {doctor_name} ಅವರೊಂದಿಗಿನ ಅಪಾಯಿಂಟ್‌ಮೆಂಟ್ ({app_date} ರಂದು {app_time} IST) ರದ್ದುಗೊಂಡಿದೆ. ಉಲ್ಲೇಖ: {ref_no}",
            title_hi="परिवार के सदस्य का अपॉइंटमेंट रद्द कर दिया गया",
            msg_hi=f"{patient_name} के लिए {doctor_name} के साथ अपॉइंटमेंट ({app_date} को {app_time} IST) रद्द कर दिया गया है। संदर्भ: {ref_no}",
            title_te="కుటుంబ సభ్యుని అపాయింట్‌మెంట్ రద్దు చేయబడింది",
            msg_te=f"{patient_name} కొరకు {doctor_name} తో అపాయింట్‌మెంట్ ({app_date} న {app_time} IST) రద్దు చేయబడింది. రెఫరెన్స్: {ref_no}",
            notif_type="CANCELLATION",
            appointment_id=appointment_id
        )

    # 3. Email Dispatch (Patient + Head)
    mail_errors = []
    booked_by_name = cancelled_data.get('booked_by_name')
    if cancelled_data.get('patient_email'):
        try:
            send_cancellation_confirmation(
                patient_email=cancelled_data['patient_email'],
                patient_name=patient_name,
                doctor_name=doctor_name,
                hospital_name=hospital_name,
                appointment_date=app_date,
                appointment_time=app_time,
                reference_no=ref_no,
                booked_by_name=booked_by_name,
                message=patient_msg_en
            )
        except Exception as e:
            if app_logger:
                app_logger.warning(f"Patient cancellation email failed: {e}")
            mail_errors.append(str(e))

    if head and head.get('email') and head['email'] != cancelled_data.get('patient_email'):
        try:
            send_cancellation_confirmation(
                patient_email=head['email'],
                patient_name=f"{head['full_name']} (Family Head for {patient_name})",
                doctor_name=doctor_name,
                hospital_name=hospital_name,
                appointment_date=app_date,
                appointment_time=app_time,
                reference_no=ref_no,
                booked_by_name=booked_by_name,
                message=head_msg_en
            )
        except Exception as e:
            if app_logger:
                app_logger.warning(f"Head cancellation email failed: {e}")
            mail_errors.append(str(e))

    if mail_errors:
        return False, mail_errors[0]
    return True, None


# ============================================================================
# SIMULATED SMS & FAMILY MEMBER NOTIFICATIONS
# ============================================================================

def format_notif_date(date_str):
    """Format 'YYYY-MM-DD' into '25 November'."""
    try:
        s = str(date_str).strip().split(" ")[0]
        dt = datetime.strptime(s, "%Y-%m-%d")
        return f"{dt.day} {dt.strftime('%B')}"
    except Exception:
        return str(date_str).strip()

def format_notif_time(time_str):
    """Format 'HH:MM' or 'HH:MM:SS' into '10:30 AM'."""
    try:
        s = str(time_str).strip()
        if "AM" in s.upper() or "PM" in s.upper():
            return s
        parts = s.split(":")
        if len(parts) >= 2:
            hour = int(parts[0])
            minute = int(parts[1])
            ampm = "AM" if hour < 12 else "PM"
            h12 = hour % 12
            if h12 == 0:
                h12 = 12
            return f"{h12}:{minute:02d} {ampm}"
        dt = datetime.strptime(s, "%H:%M")
        return dt.strftime("%I:%M %p").lstrip("0")
    except Exception:
        return str(time_str).strip()

def add_family_member_sms_notification(user_id, family_member_id, event_type, sms_text, appointment_id=None):
    """
    Simulate and record an SMS notification sent to a family member's registered mobile number.
    Stored with channel='SMS' so it can be viewed in the Notifications / Messages section.
    """
    now_str = datetime.now(IST).strftime("%Y-%m-%d %H:%M:%S")
    with get_db() as conn:
        cursor = conn.cursor()
        cursor.execute("SELECT full_name, mobile_number, relationship FROM family_members WHERE id = ?", (family_member_id,))
        mem = cursor.fetchone()
        if not mem:
            return None
        
        mem_name = mem['full_name']
        mem_phone = mem['mobile_number']
        
        cursor.execute("""
            INSERT INTO notifications (
                user_id, title, message,
                title_en, message_en,
                title_kn, message_kn,
                title_hi, message_hi,
                title_te, message_te,
                type, appointment_id, is_read, created_at,
                recipient_name, recipient_phone, channel, family_member_id
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 0, ?, ?, ?, 'SMS', ?)
        """, (
            user_id,
            f"SMS to {mem_name} ({mem_phone})",
            sms_text,
            f"SMS to {mem_name} ({mem_phone})",
            sms_text,
            f"SMS: {mem_name} ({mem_phone})",
            sms_text,
            f"SMS: {mem_name} ({mem_phone})",
            sms_text,
            f"SMS: {mem_name} ({mem_phone})",
            sms_text,
            event_type,
            appointment_id,
            now_str,
            mem_name,
            mem_phone,
            family_member_id
        ))
        return {
            'recipient_name': mem_name,
            'recipient_phone': mem_phone,
            'message': sms_text
        }

def dispatch_family_member_booking_sms(appointment_id):
    """
    Generate and log simulated SMS notification when an appointment is booked for a family member.
    Example:
    'Hello Ramesh, an appointment has been booked for you with Dr. Priya Sharma in General Medicine on 25 November at 10:30 AM.'
    """
    with get_db() as conn:
        cursor = conn.cursor()
        cursor.execute("""
            SELECT a.*, d.name as doctor_name, d.specialization,
                   fm.id as fm_id, fm.full_name as fm_name, fm.mobile_number as fm_phone, fm.user_id as fm_user_id
            FROM appointments a
            JOIN doctors d ON a.doctor_id = d.id
            JOIN family_members fm ON a.family_member_id = fm.id
            WHERE a.id = ?
        """, (appointment_id,))
        row = cursor.fetchone()
        if not row:
            return None

    mem_name = row['fm_name']
    doc_name = row['doctor_name']
    dept = row['specialization']
    date_str = format_notif_date(row['appointment_date'])
    time_str = format_notif_time(row['appointment_time'])

    sms_text = f"Hello {mem_name}, an appointment has been booked for you with {doc_name} in {dept} on {date_str} at {time_str}."
    return add_family_member_sms_notification(
        user_id=row['booked_by_user_id'],
        family_member_id=row['fm_id'],
        event_type="BOOKING",
        sms_text=sms_text,
        appointment_id=appointment_id
    )

def dispatch_family_member_reschedule_sms(appointment_id, new_date, new_time):
    """
    Generate and log simulated SMS notification when an appointment is rescheduled.
    Example:
    'Hello Ramesh, your appointment with Dr. Priya Sharma has been rescheduled to 11:00 AM on 25 November.'
    """
    with get_db() as conn:
        cursor = conn.cursor()
        cursor.execute("""
            SELECT a.*, d.name as doctor_name,
                   fm.id as fm_id, fm.full_name as fm_name, fm.mobile_number as fm_phone, fm.user_id as fm_user_id
            FROM appointments a
            JOIN doctors d ON a.doctor_id = d.id
            JOIN family_members fm ON a.family_member_id = fm.id
            WHERE a.id = ?
        """, (appointment_id,))
        row = cursor.fetchone()
        if not row:
            return None

    mem_name = row['fm_name']
    doc_name = row['doctor_name']
    date_str = format_notif_date(new_date)
    time_str = format_notif_time(new_time)

    sms_text = f"Hello {mem_name}, your appointment with {doc_name} has been rescheduled to {time_str} on {date_str}."
    return add_family_member_sms_notification(
        user_id=row['booked_by_user_id'],
        family_member_id=row['fm_id'],
        event_type="RESCHEDULE",
        sms_text=sms_text,
        appointment_id=appointment_id
    )

def dispatch_family_member_cancellation_sms(cancelled_data):
    """
    Generate and log simulated SMS notification when an appointment is cancelled.
    Example:
    'Hello Ramesh, your appointment with Dr. Priya Sharma scheduled for 11:00 AM on 25 November has been cancelled.'
    """
    fm_id = cancelled_data.get('family_member_id')
    if not fm_id:
        return None

    with get_db() as conn:
        cursor = conn.cursor()
        cursor.execute("SELECT full_name, mobile_number, user_id FROM family_members WHERE id = ?", (fm_id,))
        mem = cursor.fetchone()
        if not mem:
            return None

    mem_name = mem['full_name']
    doc_name = cancelled_data.get('doctor_name', 'Doctor')
    date_str = format_notif_date(cancelled_data.get('appointment_date'))
    time_str = format_notif_time(cancelled_data.get('appointment_time'))

    sms_text = f"Hello {mem_name}, your appointment with {doc_name} scheduled for {time_str} on {date_str} has been cancelled."
    return add_family_member_sms_notification(
        user_id=cancelled_data.get('booked_by_user_id'),
        family_member_id=fm_id,
        event_type="CANCELLATION",
        sms_text=sms_text,
        appointment_id=cancelled_data.get('id')
    )

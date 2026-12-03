import os
import json
import uuid
import sqlite3
from datetime import datetime, timedelta, date, time
from functools import wraps
from flask import (
    Flask, render_template, request, redirect, url_for,
    flash, session, g, jsonify, abort
)
from werkzeug.security import generate_password_hash, check_password_hash

from config import (
    SECRET_KEY, DATABASE_PATH, IST,
    DAILY_TIME_SLOTS, BOOKING_WINDOW_DAYS,
    CANCELLATION_CUTOFF_HOURS, SUPPORTED_LANGUAGES, DEFAULT_LANGUAGE
)
from database import get_db, init_db, get_db_connection
from seed import seed_database
from create_translations import ensure_translations, TRANSLATIONS_DATA
from email_service import (
    send_booking_confirmation,
    send_reschedule_confirmation,
    send_cancellation_confirmation,
    send_test_email,
    get_smtp_credentials,
    is_email_configured
)
from notification_service import (
    add_notification,
    get_user_notifications,
    get_unread_count,
    mark_notification_read,
    mark_all_notifications_read,
    get_family_head_for_patient,
    get_family_members_for_head,
    notify_booking_event,
    notify_reschedule_event,
    notify_cancellation_event,
    dispatch_family_member_booking_sms,
    dispatch_family_member_reschedule_sms,
    dispatch_family_member_cancellation_sms
)

app = Flask(__name__)
app.secret_key = SECRET_KEY

# Ensure database and translation files are created and seeded on startup
with app.app_context():
    init_db()
    seed_database()

TRANSLATIONS_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'translations')
try:
    ensure_translations(TRANSLATIONS_DIR)
except OSError:
    pass

# Load Translations
TRANSLATIONS = {}
for lang in SUPPORTED_LANGUAGES:
    trans_file = os.path.join(TRANSLATIONS_DIR, f'{lang}.json')
    if os.path.exists(trans_file):
        with open(trans_file, 'r', encoding='utf-8') as f:
            TRANSLATIONS[lang] = json.load(f)
    else:
        TRANSLATIONS[lang] = dict(TRANSLATIONS_DATA.get(lang, {}))

def get_current_ist_datetime():
    return datetime.now(IST)

def get_active_language():
    """Determine the active language for the current request."""
    # 1. URL parameter override
    lang_param = request.args.get('lang')
    if lang_param in SUPPORTED_LANGUAGES:
        session['lang'] = lang_param
        if 'user_id' in session:
            with get_db() as conn:
                conn.execute(
                    "UPDATE users SET preferred_language = ? WHERE id = ?",
                    (lang_param, session['user_id'])
                )
        return lang_param

    # 2. Session
    if 'lang' in session and session['lang'] in SUPPORTED_LANGUAGES:
        return session['lang']

    # 3. Logged-in user's stored preference
    if 'user_id' in session and hasattr(g, 'current_user') and g.current_user:
        user_lang = g.current_user.get('preferred_language')
        if user_lang in SUPPORTED_LANGUAGES:
            session['lang'] = user_lang
            return user_lang

    return DEFAULT_LANGUAGE

def t(key, default=None):
    """Translate a key according to the active language."""
    lang = get_active_language()
    dict_trans = TRANSLATIONS.get(lang, {})
    if key in dict_trans:
        return dict_trans[key]
    # Fallback to English
    fallback_trans = TRANSLATIONS.get(DEFAULT_LANGUAGE, {})
    if key in fallback_trans:
        return fallback_trans[key]
    return default or key

def translate_specialization(spec):
    """Translate doctor specialization using key format spec_<Name>."""
    clean_key = "spec_" + spec.replace(" ", "_").replace("&", "and").replace(",", "")
    return t(clean_key, default=spec)

ALL_FAMILY_RELATIONSHIPS = [
    'Self', 'Father', 'Mother', 'Husband', 'Wife', 'Son', 'Daughter',
    'Brother', 'Sister', 'Grandfather', 'Grandmother', 'Grandson',
    'Granddaughter', 'Uncle', 'Aunt', 'Cousin', 'Father-in-law',
    'Mother-in-law', 'Brother-in-law', 'Sister-in-law', 'Guardian',
    'Caregiver', 'Other'
]

RELATIONSHIP_ICONS = {
    'Self': '👤',
    'Father': '👨',
    'Mother': '👩',
    'Husband': '👨',
    'Wife': '👩',
    'Son': '👦',
    'Daughter': '👧',
    'Brother': '👦',
    'Sister': '👧',
    'Grandfather': '👴',
    'Grandmother': '👵',
    'Grandson': '👦',
    'Granddaughter': '👧',
    'Uncle': '👨',
    'Aunt': '👩',
    'Cousin': '👤',
    'Father-in-law': '👴',
    'Mother-in-law': '👵',
    'Brother-in-law': '👨',
    'Sister-in-law': '👩',
    'Guardian': '🛡️',
    'Caregiver': '🩺',
    'Other': '👤'
}

def get_relationship_icon(rel):
    return RELATIONSHIP_ICONS.get(rel, '👤')

def get_relationship_badge_style(rel):
    if rel in ['Mother', 'Father', 'Husband', 'Wife', 'Son', 'Daughter']:
        return "background: #ecfdf5; color: #047857; border: 1px solid #a7f3d0;"
    elif rel in ['Brother', 'Sister', 'Brother-in-law', 'Sister-in-law', 'Cousin']:
        return "background: #eff6ff; color: #1d4ed8; border: 1px solid #bfdbfe;"
    elif rel in ['Grandfather', 'Grandmother', 'Grandson', 'Granddaughter']:
        return "background: #f5f3ff; color: #6d28d9; border: 1px solid #ddd6fe;"
    elif rel in ['Uncle', 'Aunt', 'Father-in-law', 'Mother-in-law']:
        return "background: #fffbeb; color: #b45309; border: 1px solid #fde68a;"
    elif rel in ['Guardian', 'Caregiver']:
        return "background: #f0fdfa; color: #0f766e; border: 1px solid #99f6e4;"
    else:
        return "background: #f8fafc; color: #475569; border: 1px solid #cbd5e1;"

def get_relationship_avatar_style(rel, gender='Male'):
    female_rels = ['Mother', 'Wife', 'Daughter', 'Sister', 'Grandmother', 'Granddaughter', 'Aunt', 'Mother-in-law', 'Sister-in-law']
    if gender == 'Female' or rel in female_rels:
        return "background: #fce7f3; color: #be185d; border: 2px solid #fbcfe8;"
    else:
        return "background: #e0f2fe; color: #0284c7; border: 2px solid #bae6fd;"

@app.template_filter('relationship_icon')
def filter_relationship_icon(rel):
    return get_relationship_icon(rel)

@app.template_filter('relationship_badge_style')
def filter_relationship_badge_style(rel):
    return get_relationship_badge_style(rel)

@app.template_filter('relationship_avatar_style')
def filter_relationship_avatar_style(rel, gender='Male'):
    return get_relationship_avatar_style(rel, gender)

@app.context_processor
def inject_template_globals():
    """Make translation helper, current user, active lang, and helpers available to all templates."""
    active_lang = get_active_language()
    now_ist = get_current_ist_datetime()
    unread_count = 0
    if getattr(g, 'current_user', None):
        try:
            unread_count = get_unread_count(g.current_user['id'])
        except Exception:
            unread_count = 0
    return {
        't': t,
        'translate_specialization': translate_specialization,
        'current_lang': active_lang,
        'supported_languages': SUPPORTED_LANGUAGES,
        'current_user': getattr(g, 'current_user', None),
        'unread_notifications_count': unread_count,
        'now_ist': now_ist,
        'daily_slots': DAILY_TIME_SLOTS,
        'all_family_relationships': ALL_FAMILY_RELATIONSHIPS,
        'relationship_icons': RELATIONSHIP_ICONS,
        'get_relationship_icon': get_relationship_icon,
        'get_relationship_badge_style': get_relationship_badge_style,
        'get_relationship_avatar_style': get_relationship_avatar_style
    }

@app.before_request
def load_logged_in_user():
    """Load logged-in user from session into flask.g before every request."""
    user_id = session.get('user_id')
    if user_id is None:
        g.current_user = None
    else:
        with get_db() as conn:
            cursor = conn.cursor()
            cursor.execute("SELECT * FROM users WHERE id = ?", (user_id,))
            user = cursor.fetchone()
            g.current_user = dict(user) if user else None

def login_required(view):
    """Decorator to require login for patient views."""
    @wraps(view)
    def wrapped_view(**kwargs):
        if g.current_user is None:
            flash(t('login_subtitle'), 'info')
            return redirect(url_for('login', next=request.url))
        return view(**kwargs)
    return wrapped_view

# ============================================================================
# HELPER FUNCTIONS & BUSINESS LOGIC
# ============================================================================

def generate_reference_no():
    """Generate a clean, unique appointment reference number."""
    return f"MC-{datetime.now().strftime('%Y%m')}-{uuid.uuid4().hex[:6].upper()}"

def is_slot_in_past(slot_date_str, slot_time_str):
    """Check whether a given date and time slot has already passed in IST."""
    try:
        now = get_current_ist_datetime()
        slot_dt = datetime.strptime(f"{slot_date_str} {slot_time_str}", "%Y-%m-%d %H:%M")
        slot_dt = slot_dt.replace(tzinfo=IST)
        return slot_dt <= now
    except Exception:
        return True

def can_cancel_appointment(appointment_date_str, appointment_time_str):
    """Check if cancellation is permitted (must be > 2 hours before appointment)."""
    try:
        now = get_current_ist_datetime()
        slot_dt = datetime.strptime(f"{appointment_date_str} {appointment_time_str}", "%Y-%m-%d %H:%M")
        slot_dt = slot_dt.replace(tzinfo=IST)
        # Cancellation allowed only until 2 hours before
        cutoff_dt = slot_dt - timedelta(hours=CANCELLATION_CUTOFF_HOURS)
        return now < cutoff_dt
    except Exception:
        return False

def get_doctor_slots(doctor_id, target_date_str):
    """
    Return slot status matrix for a doctor on a specific date.
    Each slot has: time, is_past, is_booked, is_available.
    """
    with get_db() as conn:
        cursor = conn.cursor()
        cursor.execute("""
            SELECT appointment_time 
            FROM appointments 
            WHERE doctor_id = ? AND appointment_date = ? AND status = 'CONFIRMED'
        """, (doctor_id, target_date_str))
        booked_times = {row['appointment_time'] for row in cursor.fetchall()}

    slots_info = []
    for slot_time in DAILY_TIME_SLOTS:
        past = is_slot_in_past(target_date_str, slot_time)
        booked = slot_time in booked_times
        available = (not past) and (not booked)
        slots_info.append({
            'time': slot_time,
            'is_past': past,
            'is_booked': booked,
            'is_available': available
        })
    return slots_info

def get_smart_reschedule_suggestions(doctor_id, exclude_date=None, exclude_time=None, limit=5):
    """
    Objective 2: SMART RESCHEDULING
    If a chosen slot is taken or when rescheduling, suggest the next available slots
    for the same doctor, starting from nearest future date/time.
    """
    now = get_current_ist_datetime()
    today = now.date()
    suggestions = []

    with get_db() as conn:
        cursor = conn.cursor()
        # Fetch all confirmed slots for this doctor for the next 14 days
        end_date = today + timedelta(days=BOOKING_WINDOW_DAYS)
        cursor.execute("""
            SELECT appointment_date, appointment_time 
            FROM appointments 
            WHERE doctor_id = ? 
              AND status = 'CONFIRMED' 
              AND appointment_date >= ? 
              AND appointment_date <= ?
        """, (doctor_id, today.strftime("%Y-%m-%d"), end_date.strftime("%Y-%m-%d")))
        booked_set = {(row['appointment_date'], row['appointment_time']) for row in cursor.fetchall()}

    # Scan upcoming 14 days
    for day_offset in range(BOOKING_WINDOW_DAYS + 1):
        check_date = today + timedelta(days=day_offset)
        check_date_str = check_date.strftime("%Y-%m-%d")

        for slot_time in DAILY_TIME_SLOTS:
            # Exclude current slot if specified
            if exclude_date and exclude_time:
                if check_date_str == exclude_date and slot_time == exclude_time:
                    continue

            # Check if past in IST
            if is_slot_in_past(check_date_str, slot_time):
                continue

            # Check if booked
            if (check_date_str, slot_time) in booked_set:
                continue

            suggestions.append({
                'date': check_date_str,
                'time': slot_time,
                'display_date': check_date.strftime("%a, %d %b %Y")
            })

            if len(suggestions) >= limit:
                return suggestions

    return suggestions

def can_manage_patient(current_user_id, patient_id):
    """
    Objective 5 & Family Head Role Authorization:
    - Patients can always manage their own appointments.
    - Family Head (is_family_head = 1) can manage (book, reschedule, cancel)
      appointments for any approved (ACCEPTED) family member.
    - Regular members can only manage their own appointments.
    - Unlinked users cannot access or manage other users' data.
    """
    if current_user_id == patient_id:
        return True

    with get_db() as conn:
        cursor = conn.cursor()
        # Verify current_user is a family head
        cursor.execute("SELECT is_family_head FROM users WHERE id = ?", (current_user_id,))
        u = cursor.fetchone()
        if not u or not u['is_family_head']:
            return False

        # Verify an ACCEPTED family link exists between Head and Member
        cursor.execute("""
            SELECT id FROM family_links 
            WHERE status = 'ACCEPTED' AND (
                (sender_id = ? AND receiver_id = ?) OR 
                (sender_id = ? AND receiver_id = ?)
            )
        """, (current_user_id, patient_id, patient_id, current_user_id))
        return cursor.fetchone() is not None

def can_access_appointment(current_user_id, appointment):
    """
    Verify if current_user_id is authorized to view/manage this appointment.
    Guards against IDOR (URL tampering).
    """
    if not appointment:
        return False
    if appointment.get('booked_by_user_id') == current_user_id:
        return True
    return can_manage_patient(current_user_id, appointment['patient_id'])

def get_user_family_members(user_id):
    """Fetch all family members managed by this user, including their next upcoming appointment."""
    today_str = get_current_ist_datetime().strftime("%Y-%m-%d")
    with get_db() as conn:
        cursor = conn.cursor()
        cursor.execute("""
            SELECT * FROM family_members 
            WHERE user_id = ? 
            ORDER BY id ASC
        """, (user_id,))
        members = [dict(row) for row in cursor.fetchall()]

        for m in members:
            cursor.execute("""
                SELECT a.id, a.reference_no, a.appointment_date, a.appointment_time, a.status,
                       d.name as doctor_name, d.specialization, h.name as hospital_name
                FROM appointments a
                JOIN doctors d ON a.doctor_id = d.id
                JOIN hospitals h ON d.hospital_id = h.id
                WHERE a.family_member_id = ? AND a.status = 'CONFIRMED' AND a.appointment_date >= ?
                ORDER BY a.appointment_date ASC, a.appointment_time ASC
                LIMIT 1
            """, (m['id'], today_str))
            up = cursor.fetchone()
            m['upcoming_appointment'] = dict(up) if up else None

            cursor.execute("""
                SELECT COUNT(*) FROM appointments WHERE family_member_id = ?
            """, (m['id'],))
            m['total_appointments'] = cursor.fetchone()[0]

            cursor.execute("""
                SELECT a.id, a.reference_no, a.appointment_date, a.appointment_time, a.status,
                       d.name as doctor_name, d.specialization, h.name as hospital_name
                FROM appointments a
                JOIN doctors d ON a.doctor_id = d.id
                JOIN hospitals h ON d.hospital_id = h.id
                WHERE a.family_member_id = ?
                ORDER BY a.appointment_date DESC, a.appointment_time DESC
                LIMIT 5
            """, (m['id'],))
            m['recent_appointments'] = [dict(r) for r in cursor.fetchall()]

        return members

def ensure_demo_family_members(user_id):
    """Ensure the 3 required sample family members exist for demonstration."""
    sample_members = [
        ("Lakshmi", "Mother", "9876543220", 58, "Female"),
        ("Ramesh", "Father", "9876543210", 62, "Male"),
        ("Ananya", "Sister", "9876543221", 26, "Female")
    ]
    now_str = get_current_ist_datetime().strftime("%Y-%m-%d %H:%M:%S")
    with get_db() as conn:
        cursor = conn.cursor()
        cursor.execute("SELECT COUNT(*) FROM family_members WHERE user_id = ?", (user_id,))
        count = cursor.fetchone()[0]
        if count == 0:
            for name, rel, mob, age, gen in sample_members:
                cursor.execute("""
                    INSERT INTO family_members (user_id, full_name, relationship, mobile_number, age, gender, created_at)
                    VALUES (?, ?, ?, ?, ?, ?, ?)
                """, (user_id, name, rel, mob, age, gen, now_str))

def get_user_approved_family_members(user_id):
    """Fetch list of user objects who have ACCEPTED family relationship with user_id."""
    with get_db() as conn:
        cursor = conn.cursor()
        cursor.execute("""
            SELECT u.id, u.full_name, u.email, u.phone, fl.relationship, fl.id as link_id
            FROM family_links fl
            JOIN users u ON (
                CASE 
                    WHEN fl.sender_id = ? THEN u.id = fl.receiver_id 
                    ELSE u.id = fl.sender_id 
                END
            )
            WHERE (fl.sender_id = ? OR fl.receiver_id = ?) AND fl.status = 'ACCEPTED'
        """, (user_id, user_id, user_id))
        return [dict(row) for row in cursor.fetchall()]

# ============================================================================
# AUTHENTICATION & CORE ROUTES
# ============================================================================

@app.route('/')
def index():
    """Home landing page with healthcare highlights and fast access."""
    with get_db() as conn:
        cursor = conn.cursor()
        cursor.execute("SELECT COUNT(*) FROM hospitals")
        hospitals_count = cursor.fetchone()[0]
        cursor.execute("SELECT COUNT(*) FROM doctors")
        doctors_count = cursor.fetchone()[0]
        
        # Featured doctors for showcase
        cursor.execute("""
            SELECT d.*, h.name as hospital_name, h.area as hospital_area
            FROM doctors d
            JOIN hospitals h ON d.hospital_id = h.id
            ORDER BY d.rating DESC
            LIMIT 4
        """)
        featured_doctors = [dict(row) for row in cursor.fetchall()]

    return render_template(
        'index.html',
        hospitals_count=hospitals_count,
        doctors_count=doctors_count,
        featured_doctors=featured_doctors
    )

@app.route('/register', methods=['GET', 'POST'])
def register():
    """Patient registration route."""
    if g.current_user:
        return redirect(url_for('dashboard'))

    if request.method == 'POST':
        full_name = request.form.get('full_name', '').strip()
        email = request.form.get('email', '').strip().lower()
        phone = request.form.get('phone', '').strip()
        password = request.form.get('password', '')
        confirm_password = request.form.get('confirm_password', '')
        pref_lang = request.form.get('preferred_language', 'en')

        # Backend validations
        if not full_name or not email or not phone or not password:
            flash(t('msg_login_failed'), 'danger')
            return render_template('register.html')

        if password != confirm_password:
            flash(t('msg_password_mismatch'), 'danger')
            return render_template('register.html')

        if len(password) < 6:
            flash("Password must be at least 6 characters long.", 'danger')
            return render_template('register.html')

        pw_hash = generate_password_hash(password)
        now_str = get_current_ist_datetime().strftime("%Y-%m-%d %H:%M:%S")

        with get_db() as conn:
            cursor = conn.cursor()
            try:
                cursor.execute("""
                    INSERT INTO users (email, password_hash, full_name, phone, preferred_language, created_at)
                    VALUES (?, ?, ?, ?, ?, ?)
                """, (email, pw_hash, full_name, phone, pref_lang, now_str))
                flash(t('msg_register_success'), 'success')
                return redirect(url_for('login'))
            except sqlite3.IntegrityError:
                flash(t('msg_register_email_exists'), 'danger')
                return render_template('register.html')

    return render_template('register.html')

@app.route('/login', methods=['GET', 'POST'])
def login():
    """Patient login route."""
    if g.current_user:
        return redirect(url_for('dashboard'))

    if request.method == 'POST':
        email = request.form.get('email', '').strip().lower()
        password = request.form.get('password', '')
        next_page = request.form.get('next') or url_for('dashboard')

        with get_db() as conn:
            cursor = conn.cursor()
            cursor.execute("SELECT * FROM users WHERE email = ? OR phone = ?", (email, email))
            user = cursor.fetchone()

            if user and check_password_hash(user['password_hash'], password):
                session.clear()
                session['user_id'] = user['id']
                session['lang'] = user['preferred_language'] or DEFAULT_LANGUAGE
                flash(t('msg_login_success'), 'success')
                return redirect(next_page)
            else:
                flash(t('msg_login_failed'), 'danger')

    return render_template('login.html')

@app.route('/logout')
def logout():
    """Logout current user."""
    session.clear()
    flash("You have been successfully logged out.", 'info')
    return redirect(url_for('index'))

@app.route('/set-language/<lang>')
def set_language(lang):
    """Switch active application language across sessions and database preference."""
    if lang in SUPPORTED_LANGUAGES:
        session['lang'] = lang
        if getattr(g, 'current_user', None):
            with get_db() as conn:
                conn.execute(
                    "UPDATE users SET preferred_language = ? WHERE id = ?",
                    (lang, g.current_user['id'])
                )
        flash(t('msg_lang_updated'), 'success')

    # Return to referrer or home (stripping obsolete ?lang= from query)
    ref = request.referrer
    if ref and ('/set-language/' not in ref):
        try:
            from urllib.parse import urlparse, parse_qs, urlencode, urlunparse
            parsed = urlparse(ref)
            qs = parse_qs(parsed.query)
            if 'lang' in qs:
                del qs['lang']
            new_query = urlencode(qs, doseq=True)
            clean_ref = urlunparse((parsed.scheme, parsed.netloc, parsed.path, parsed.params, new_query, parsed.fragment))
            return redirect(clean_ref)
        except Exception:
            return redirect(ref)
    return redirect(url_for('index'))

@app.route('/language-settings', methods=['GET', 'POST'])
@login_required
def language_settings():
    """Dedicated language preference settings page."""
    if request.method == 'POST':
        selected_lang = request.form.get('language')
        if selected_lang in SUPPORTED_LANGUAGES:
            session['lang'] = selected_lang
            with get_db() as conn:
                conn.execute(
                    "UPDATE users SET preferred_language = ? WHERE id = ?",
                    (selected_lang, g.current_user['id'])
                )
            flash(t('msg_lang_updated'), 'success')
            return redirect(url_for('language_settings'))
    return render_template('language.html')

# ============================================================================
# PATIENT DASHBOARD & DOCTORS DIRECTORY
# ============================================================================

@app.route('/dashboard')
@login_required
def dashboard():
    """Patient personal dashboard."""
    user_id = g.current_user['id']
    now = get_current_ist_datetime()
    today_str = now.strftime("%Y-%m-%d")

    ensure_demo_family_members(user_id)
    managed_family_members = get_user_family_members(user_id)

    with get_db() as conn:
        cursor = conn.cursor()

        # Upcoming appointments for current user or where user booked for family
        cursor.execute("""
            SELECT a.*, d.name as doctor_name, d.specialization, h.name as hospital_name,
                   COALESCE(fm.full_name, p.full_name) as patient_name,
                   COALESCE(fm.relationship, CASE WHEN a.patient_id != a.booked_by_user_id THEN 'Family Member' ELSE 'Myself' END) as relationship,
                   COALESCE(fm.mobile_number, p.phone) as patient_phone,
                   b.full_name as booked_by_name
            FROM appointments a
            JOIN doctors d ON a.doctor_id = d.id
            JOIN hospitals h ON d.hospital_id = h.id
            JOIN users p ON a.patient_id = p.id
            JOIN users b ON a.booked_by_user_id = b.id
            LEFT JOIN family_members fm ON a.family_member_id = fm.id
            WHERE (a.patient_id = ? OR a.booked_by_user_id = ?)
              AND a.status = 'CONFIRMED'
              AND a.appointment_date >= ?
            ORDER BY a.appointment_date ASC, a.appointment_time ASC
            LIMIT 5
        """, (user_id, user_id, today_str))
        upcoming_appointments = [dict(row) for row in cursor.fetchall()]

        # Filter out past slots of today
        valid_upcoming = []
        for appt in upcoming_appointments:
            if not is_slot_in_past(appt['appointment_date'], appt['appointment_time']):
                valid_upcoming.append(appt)

        # Count stats
        cursor.execute("""
            SELECT COUNT(*) FROM appointments 
            WHERE (patient_id = ? OR booked_by_user_id = ?) AND status = 'CONFIRMED'
        """, (user_id, user_id))
        total_active = cursor.fetchone()[0]

        cursor.execute("""
            SELECT COUNT(*) FROM appointments 
            WHERE (patient_id = ? OR booked_by_user_id = ?) AND status = 'COMPLETED'
        """, (user_id, user_id))
        total_completed = cursor.fetchone()[0]

    family_members = get_user_approved_family_members(user_id) if g.current_user.get('is_family_head') else []

    return render_template(
        'dashboard.html',
        upcoming_appointments=valid_upcoming,
        total_active=total_active,
        total_completed=total_completed,
        family_members=family_members,
        managed_family_members=managed_family_members
    )

@app.route('/doctors')
def doctors():
    """Find doctors directory with search and multi-filtering."""
    search_query = request.args.get('q', '').strip()
    specialization_filter = request.args.get('specialization', '').strip()
    hospital_filter = request.args.get('hospital', '').strip()

    with get_db() as conn:
        cursor = conn.cursor()

        # Get list of specializations & hospitals for dropdown filters
        cursor.execute("SELECT DISTINCT specialization FROM doctors ORDER BY specialization")
        all_specializations = [row['specialization'] for row in cursor.fetchall()]

        cursor.execute("SELECT id, name, area FROM hospitals ORDER BY name")
        all_hospitals = [dict(row) for row in cursor.fetchall()]

        query = """
            SELECT d.*, h.name as hospital_name, h.area as hospital_area, h.city as hospital_city
            FROM doctors d
            JOIN hospitals h ON d.hospital_id = h.id
            WHERE 1=1
        """
        params = []

        if search_query:
            query += " AND (d.name LIKE ? OR d.specialization LIKE ? OR d.qualifications LIKE ? OR h.name LIKE ?)"
            wildcard = f"%{search_query}%"
            params.extend([wildcard, wildcard, wildcard, wildcard])

        if specialization_filter:
            query += " AND d.specialization = ?"
            params.append(specialization_filter)

        if hospital_filter:
            query += " AND d.hospital_id = ?"
            params.append(hospital_filter)

        query += " ORDER BY d.rating DESC, d.experience_years DESC"
        cursor.execute(query, params)
        doctors_list = [dict(row) for row in cursor.fetchall()]

    return render_template(
        'doctors.html',
        doctors=doctors_list,
        all_specializations=all_specializations,
        all_hospitals=all_hospitals,
        search_query=search_query,
        selected_specialization=specialization_filter,
        selected_hospital=hospital_filter
    )

@app.route('/doctors/<int:doctor_id>')
def doctor_detail(doctor_id):
    """Doctor details, qualifications, and date-wise slot calendar."""
    now = get_current_ist_datetime()
    today_str = now.strftime("%Y-%m-%d")
    selected_date = request.args.get('date', today_str)

    # Validate selected date within 14-day window
    try:
        dt_val = datetime.strptime(selected_date, "%Y-%m-%d").date()
        min_date = now.date()
        max_date = now.date() + timedelta(days=BOOKING_WINDOW_DAYS)
        if dt_val < min_date or dt_val > max_date:
            selected_date = today_str
    except Exception:
        selected_date = today_str

    with get_db() as conn:
        cursor = conn.cursor()
        cursor.execute("""
            SELECT d.*, h.name as hospital_name, h.area as hospital_area, 
                   h.address as hospital_address, h.phone as hospital_phone,
                   h.emergency_contact
            FROM doctors d
            JOIN hospitals h ON d.hospital_id = h.id
            WHERE d.id = ?
        """, (doctor_id,))
        doctor = cursor.fetchone()

        if not doctor:
            abort(404)

        doctor = dict(doctor)

    # Generate available dates for calendar tabs (next 14 days)
    available_dates = []
    for day_offset in range(BOOKING_WINDOW_DAYS):
        d = now.date() + timedelta(days=day_offset)
        available_dates.append({
            'date_str': d.strftime("%Y-%m-%d"),
            'day_name': d.strftime("%a"),
            'day_number': d.strftime("%d"),
            'month_name': d.strftime("%b")
        })

    slots = get_doctor_slots(doctor_id, selected_date)

    return render_template(
        'doctor_detail.html',
        doctor=doctor,
        available_dates=available_dates,
        selected_date=selected_date,
        slots=slots
    )

# ============================================================================
# APPOINTMENT BOOKING & CONFIRMATION
# ============================================================================

@app.route('/book')
@login_required
def book_wizard():
    """
    Step-by-Step Family Appointment Booking Wizard:
    Step 1: Who is this appointment for? (Myself, Saved Family Members, Add New)
    Step 2: Select Department
    Step 3: Select Doctor
    """
    user_id = g.current_user['id']
    ensure_demo_family_members(user_id)
    managed_members = get_user_family_members(user_id)

    target_type = request.args.get('target_type')  # 'self' or 'family'
    member_id = request.args.get('member_id')
    department = request.args.get('department')

    selected_member = None
    if target_type == 'family' and member_id:
        try:
            m_id = int(member_id)
            for m in managed_members:
                if m['id'] == m_id:
                    selected_member = m
                    break
        except (ValueError, TypeError):
            pass

    with get_db() as conn:
        cursor = conn.cursor()
        cursor.execute("SELECT DISTINCT specialization FROM doctors ORDER BY specialization ASC")
        departments = [row[0] for row in cursor.fetchall()]

        doctors_list = []
        if department:
            cursor.execute("""
                SELECT d.*, h.name as hospital_name, h.area as hospital_area
                FROM doctors d
                JOIN hospitals h ON d.hospital_id = h.id
                WHERE d.specialization = ?
                ORDER BY d.rating DESC, d.experience_years DESC
            """, (department,))
            doctors_list = [dict(r) for r in cursor.fetchall()]

    return render_template(
        'book_wizard.html',
        managed_members=managed_members,
        target_type=target_type,
        member_id=member_id,
        selected_member=selected_member,
        departments=departments,
        selected_department=department,
        doctors=doctors_list
    )

@app.route('/book/<int:doctor_id>', methods=['GET', 'POST'])
@login_required
def book_appointment(doctor_id):
    """
    Book appointment for self or a family member.
    Enforces atomic transaction and partial UNIQUE index constraint.
    Dispatches simulated SMS notification when booking for a family member.
    """
    user_id = g.current_user['id']
    now = get_current_ist_datetime()
    today_str = now.strftime("%Y-%m-%d")

    # Target slot from query params or form
    target_date = request.args.get('date') or request.form.get('appointment_date') or today_str
    target_time = request.args.get('time') or request.form.get('appointment_time') or "09:00"

    ensure_demo_family_members(user_id)
    managed_members = get_user_family_members(user_id)
    family_members = get_user_approved_family_members(user_id) if g.current_user.get('is_family_head') else []

    target_type = request.form.get('target_type') or request.args.get('target_type')
    selected_member_id = request.form.get('family_member_id') or request.args.get('member_id')

    if not target_type:
        target_type = 'family' if selected_member_id else 'self'

    selected_member = None
    if selected_member_id and str(selected_member_id) not in ('', 'self', '0'):
        try:
            m_id = int(selected_member_id)
            for m in managed_members:
                if m['id'] == m_id:
                    selected_member = m
                    break
        except (ValueError, TypeError):
            pass

    with get_db() as conn:
        cursor = conn.cursor()
        cursor.execute("""
            SELECT d.*, h.name as hospital_name, h.area as hospital_area
            FROM doctors d
            JOIN hospitals h ON d.hospital_id = h.id
            WHERE d.id = ?
        """, (doctor_id,))
        doctor = cursor.fetchone()

        if not doctor:
            abort(404)
        doctor = dict(doctor)

    if request.method == 'POST':
        app_date = request.form.get('appointment_date', '').strip()
        app_time = request.form.get('appointment_time', '').strip()
        reason = request.form.get('reason', '').strip()

        form_fm_id = request.form.get('family_member_id')
        form_patient_id = request.form.get('patient_id')

        fm_record = None
        if form_fm_id and str(form_fm_id) not in ('', 'self', '0'):
            try:
                fm_id_int = int(form_fm_id)
                for m in managed_members:
                    if m['id'] == fm_id_int:
                        fm_record = m
                        break
            except (ValueError, TypeError):
                fm_record = None

        if fm_record:
            patient_id = user_id
            target_family_member_id = fm_record['id']
            patient_type = 'FAMILY'
        elif form_patient_id and int(form_patient_id) != user_id:
            # Legacy patient ID (mutual links)
            patient_id = int(form_patient_id)
            if not can_manage_patient(user_id, patient_id):
                flash(t('msg_unauthorized_access'), 'danger')
                return redirect(url_for('doctors'))
            target_family_member_id = None
            patient_type = 'FAMILY'
        else:
            patient_id = user_id
            target_family_member_id = None
            patient_type = 'SELF'

        # Check date within 14-day window
        try:
            req_date = datetime.strptime(app_date, "%Y-%m-%d").date()
            if req_date < now.date() or req_date > (now.date() + timedelta(days=BOOKING_WINDOW_DAYS)):
                flash("Appointment date must be within the next 14 days.", 'danger')
                return redirect(url_for('book_appointment', doctor_id=doctor_id, date=app_date, time=app_time))
        except ValueError:
            flash("Invalid date format.", 'danger')
            return redirect(url_for('book_appointment', doctor_id=doctor_id))

        # Check if slot in past
        if is_slot_in_past(app_date, app_time):
            flash(t('msg_slot_past'), 'danger')
            return redirect(url_for('book_appointment', doctor_id=doctor_id, date=app_date))

        ref_no = generate_reference_no()
        now_str = now.strftime("%Y-%m-%d %H:%M:%S")

        conn = get_db_connection()
        try:
            conn.execute("BEGIN IMMEDIATE")
            cursor = conn.cursor()

            # Pre-check active confirmed booking
            cursor.execute("""
                SELECT id FROM appointments 
                WHERE doctor_id = ? AND appointment_date = ? AND appointment_time = ? AND status = 'CONFIRMED'
            """, (doctor_id, app_date, app_time))
            existing = cursor.fetchone()

            if existing:
                conn.execute("ROLLBACK")
                conn.close()
                flash(t('msg_slot_occupied'), 'warning')
                suggestions = get_smart_reschedule_suggestions(doctor_id, limit=4)
                return render_template(
                    'book.html',
                    doctor=doctor,
                    managed_members=managed_members,
                    family_members=family_members,
                    selected_member=selected_member,
                    target_type=target_type,
                    selected_date=app_date,
                    selected_time=app_time,
                    slot_occupied=True,
                    suggestions=suggestions
                )

            # Insert new booking
            cursor.execute("""
                INSERT INTO appointments (
                    reference_no, patient_id, booked_by_user_id, doctor_id, 
                    appointment_date, appointment_time, status, reason, created_at,
                    family_member_id, patient_type
                )
                VALUES (?, ?, ?, ?, ?, ?, 'CONFIRMED', ?, ?, ?, ?)
            """, (ref_no, patient_id, user_id, doctor_id, app_date, app_time, reason, now_str, target_family_member_id, patient_type))

            new_appt_id = cursor.lastrowid
            conn.execute("COMMIT")
            conn.close()

            # If booked for family member, dispatch simulated SMS notification!
            sms_data = None
            if target_family_member_id:
                try:
                    sms_data = dispatch_family_member_booking_sms(new_appt_id)
                except Exception as sms_err:
                    app.logger.warning(f"Simulated SMS error: {sms_err}")

            # In-App Notifications & Email Dispatch
            try:
                mail_ok, mail_err = notify_booking_event(new_appt_id, app_logger=app.logger)
                if not mail_ok and mail_err:
                    app.logger.warning(f"Email confirmation failed: {mail_err}")
                    flash(f"{t('msg_email_warning')} ({mail_err})", 'warning')
            except Exception as mail_err:
                app.logger.warning(f"Email confirmation failed: {mail_err}")
                flash(f"{t('msg_email_warning')} ({mail_err})", 'warning')

            if sms_data:
                flash(f"Appointment confirmed! 📱 Notification sent to {sms_data['recipient_name']} ({sms_data['recipient_phone']}): '{sms_data['message']}'", 'success')
            else:
                flash(t('msg_booking_success'), 'success')

            return redirect(url_for('confirmation', appointment_id=new_appt_id))

        except sqlite3.IntegrityError:
            conn.execute("ROLLBACK")
            conn.close()
            flash(t('msg_slot_occupied'), 'warning')
            suggestions = get_smart_reschedule_suggestions(doctor_id, limit=4)
            return render_template(
                'book.html',
                doctor=doctor,
                managed_members=managed_members,
                family_members=family_members,
                selected_member=selected_member,
                target_type=target_type,
                selected_date=app_date,
                selected_time=app_time,
                slot_occupied=True,
                suggestions=suggestions
            )
        except Exception as e:
            conn.execute("ROLLBACK")
            conn.close()
            flash(f"Booking error: {str(e)}", 'danger')
            return redirect(url_for('book_appointment', doctor_id=doctor_id))

    return render_template(
        'book.html',
        doctor=doctor,
        managed_members=managed_members,
        family_members=family_members,
        selected_member=selected_member,
        target_type=target_type,
        selected_date=target_date,
        selected_time=target_time,
        slot_occupied=False,
        suggestions=[]
    )

@app.route('/confirmation/<int:appointment_id>')
@login_required
def confirmation(appointment_id):
    """Booking confirmation and printable receipt view."""
    user_id = g.current_user['id']

    with get_db() as conn:
        cursor = conn.cursor()
        cursor.execute("""
            SELECT a.*, d.name as doctor_name, d.specialization, d.consultation_fee,
                   h.name as hospital_name, h.area as hospital_area, h.address as hospital_address,
                   COALESCE(fm.full_name, p.full_name) as patient_name,
                   COALESCE(fm.mobile_number, p.phone) as patient_phone,
                   COALESCE(fm.relationship, CASE WHEN a.patient_id != a.booked_by_user_id THEN 'Family Member' ELSE 'Myself' END) as relationship,
                   b.full_name as booked_by_name
            FROM appointments a
            JOIN doctors d ON a.doctor_id = d.id
            JOIN hospitals h ON d.hospital_id = h.id
            JOIN users p ON a.patient_id = p.id
            JOIN users b ON a.booked_by_user_id = b.id
            LEFT JOIN family_members fm ON a.family_member_id = fm.id
            WHERE a.id = ?
        """, (appointment_id,))
        appointment = cursor.fetchone()

        if not appointment:
            abort(404)

        appointment = dict(appointment)

        # IDOR check: Is current user authorized?
        if not can_access_appointment(user_id, appointment):
            flash(t('msg_unauthorized_access'), 'danger')
            return redirect(url_for('dashboard'))

    return render_template('confirmation.html', appointment=appointment)

# ============================================================================
# MY APPOINTMENTS, RESCHEDULING & CANCELLATION
# ============================================================================

@app.route('/appointments')
@login_required
def my_appointments():
    """
    List appointments for user and family members.
    Supports filtering: All Appointments, My Appointments, Family Appointments, or by Member.
    """
    user_id = g.current_user['id']
    is_head = bool(g.current_user.get('is_family_head'))
    active_tab = request.args.get('tab', 'upcoming')
    appt_filter = request.args.get('filter', 'all')  # 'all', 'self', 'family'
    patient_filter = request.args.get('patient_id')
    member_filter = request.args.get('member_id')

    ensure_demo_family_members(user_id)
    managed_members = get_user_family_members(user_id)
    family_members = get_user_approved_family_members(user_id) if is_head else []

    selected_member_name = None
    selected_patient_id = None

    with get_db() as conn:
        cursor = conn.cursor()

        query = """
            SELECT a.*, d.name as doctor_name, d.specialization, d.consultation_fee,
                   h.name as hospital_name, h.area as hospital_area,
                   COALESCE(fm.full_name, p.full_name) as patient_name,
                   p.id as patient_id,
                   COALESCE(fm.relationship, CASE WHEN a.patient_id != a.booked_by_user_id THEN 'Family Member' ELSE 'Myself' END) as relationship,
                   COALESCE(fm.mobile_number, p.phone) as patient_phone,
                   b.full_name as booked_by_name,
                   fm.id as member_id
            FROM appointments a
            JOIN doctors d ON a.doctor_id = d.id
            JOIN hospitals h ON d.hospital_id = h.id
            JOIN users p ON a.patient_id = p.id
            JOIN users b ON a.booked_by_user_id = b.id
            LEFT JOIN family_members fm ON a.family_member_id = fm.id
            WHERE (a.booked_by_user_id = ? OR a.patient_id = ?)
        """
        params = [user_id, user_id]

        if patient_filter:
            try:
                p_id = int(patient_filter)
                selected_patient_id = p_id
                query += " AND a.patient_id = ?"
                params.append(p_id)
                if p_id == user_id:
                    selected_member_name = g.current_user['full_name'] + " (Self)"
                else:
                    for m in family_members:
                        if m['id'] == p_id:
                            selected_member_name = m['full_name']
                            break
            except (ValueError, TypeError):
                pass
        elif member_filter:
            try:
                m_id = int(member_filter)
                query += " AND a.family_member_id = ?"
                params.append(m_id)
                for m in managed_members:
                    if m['id'] == m_id:
                        selected_member_name = f"{m['full_name']} ({m['relationship']})"
                        break
            except (ValueError, TypeError):
                pass
        elif appt_filter == 'self':
            query += " AND (a.family_member_id IS NULL AND a.patient_id = ?)"
            params.append(user_id)
        elif appt_filter == 'family':
            query += " AND (a.family_member_id IS NOT NULL OR a.patient_id != ?)"
            params.append(user_id)

        query += " ORDER BY a.appointment_date DESC, a.appointment_time DESC"
        cursor.execute(query, params)
        all_appts = [dict(row) for row in cursor.fetchall()]

    now = get_current_ist_datetime()
    upcoming = []
    completed = []
    cancelled = []

    for appt in all_appts:
        appt['can_cancel'] = False
        if appt['status'] == 'CONFIRMED':
            if is_slot_in_past(appt['appointment_date'], appt['appointment_time']):
                completed.append(appt)
            else:
                appt['can_cancel'] = can_cancel_appointment(appt['appointment_date'], appt['appointment_time'])
                upcoming.append(appt)
        elif appt['status'] in ('CANCELLED', 'RESCHEDULED'):
            cancelled.append(appt)
        elif appt['status'] == 'COMPLETED':
            completed.append(appt)

    # Sort upcoming earliest first
    upcoming.sort(key=lambda x: (x['appointment_date'], x['appointment_time']))

    return render_template(
        'appointments.html',
        active_tab=active_tab,
        appt_filter=appt_filter,
        upcoming=upcoming,
        completed=completed,
        cancelled=cancelled,
        family_members=family_members,
        managed_members=managed_members,
        selected_patient_id=selected_patient_id,
        selected_member_id=member_filter,
        selected_member_name=selected_member_name,
        is_head=is_head
    )

@app.route('/appointments/cancel/<int:appointment_id>', methods=['POST'])
@app.route('/cancel/<int:appointment_id>', methods=['POST'])
@login_required
def cancel_appointment(appointment_id):
    """
    Objective 4: Slot Recovery via Cancellation.
    Releases the slot if cancelled > 2 hours before appointment time.
    Generates updated cancellation notification for family member.
    """
    user_id = g.current_user['id']
    now = get_current_ist_datetime()

    with get_db() as conn:
        cursor = conn.cursor()
        cursor.execute("SELECT * FROM appointments WHERE id = ?", (appointment_id,))
        appt = cursor.fetchone()

        if not appt:
            flash("Appointment not found.", 'danger')
            return redirect(url_for('my_appointments'))

        appt = dict(appt)

        # IDOR Authorization check
        if not can_access_appointment(user_id, appt):
            flash(t('msg_unauthorized_access'), 'danger')
            return redirect(url_for('my_appointments'))

        if appt['status'] != 'CONFIRMED':
            flash("This appointment cannot be cancelled.", 'warning')
            return redirect(url_for('my_appointments'))

        # Check 2-hour rule
        if not can_cancel_appointment(appt['appointment_date'], appt['appointment_time']):
            flash(t('msg_cancellation_too_late'), 'danger')
            return redirect(url_for('my_appointments'))

        now_str = now.strftime("%Y-%m-%d %H:%M:%S")
        cursor.execute("""
            UPDATE appointments 
            SET status = 'CANCELLED', cancelled_at = ? 
            WHERE id = ?
        """, (now_str, appointment_id))

        # Retrieve appointment & patient details for notification
        cursor.execute("""
            SELECT a.*, d.name as doctor_name, h.name as hospital_name,
                   COALESCE(fm.full_name, p.full_name) as patient_name,
                   p.email as patient_email,
                   b.full_name as booked_by_name
            FROM appointments a
            JOIN doctors d ON a.doctor_id = d.id
            JOIN hospitals h ON d.hospital_id = h.id
            JOIN users p ON a.patient_id = p.id
            JOIN users b ON a.booked_by_user_id = b.id
            LEFT JOIN family_members fm ON a.family_member_id = fm.id
            WHERE a.id = ?
        """, (appointment_id,))
        cancelled_data = cursor.fetchone()

    # In-App Notifications & Email Dispatch (notify both member and head)
    if cancelled_data:
        sms_res = None
        if cancelled_data['family_member_id']:
            try:
                sms_res = dispatch_family_member_cancellation_sms(dict(cancelled_data))
            except Exception as sms_err:
                app.logger.warning(f"Simulated cancellation SMS error: {sms_err}")

        try:
            mail_ok, mail_err = notify_cancellation_event(dict(cancelled_data), app_logger=app.logger)
            if not mail_ok and mail_err:
                app.logger.warning(f"Cancellation email notification failed: {mail_err}")
                flash(f"{t('msg_cancel_email_warning')} ({mail_err})", 'warning')
        except Exception as mail_err:
            app.logger.warning(f"Cancellation email notification failed: {mail_err}")
            flash(f"{t('msg_cancel_email_warning')} ({mail_err})", 'warning')

        if sms_res:
            flash(f"Appointment cancelled. 📱 Notification sent to {sms_res['recipient_name']} ({sms_res['recipient_phone']}): '{sms_res['message']}'", 'info')
        else:
            flash(t('msg_cancellation_success'), 'success')
    else:
        flash(t('msg_cancellation_success'), 'success')

    return redirect(url_for('my_appointments'))

@app.route('/reschedule/<int:appointment_id>', methods=['GET', 'POST'])
@login_required
def reschedule_appointment(appointment_id):
    """
    Objective 2 & 4: Smart Rescheduling & Slot Recovery.
    Books new slot first; only when new slot is secured is old slot released.
    Generates updated rescheduling notification for family member.
    """
    user_id = g.current_user['id']
    now = get_current_ist_datetime()

    with get_db() as conn:
        cursor = conn.cursor()
        cursor.execute("""
            SELECT a.*, d.name as doctor_name, d.specialization,
                   h.name as hospital_name,
                   COALESCE(fm.full_name, p.full_name) as patient_name
            FROM appointments a
            JOIN doctors d ON a.doctor_id = d.id
            JOIN hospitals h ON d.hospital_id = h.id
            JOIN users p ON a.patient_id = p.id
            LEFT JOIN family_members fm ON a.family_member_id = fm.id
            WHERE a.id = ?
        """, (appointment_id,))
        appt = cursor.fetchone()

        if not appt:
            flash("Appointment not found.", 'danger')
            return redirect(url_for('my_appointments'))

        appt = dict(appt)

        # IDOR Authorization check
        if not can_access_appointment(user_id, appt):
            flash(t('msg_unauthorized_access'), 'danger')
            return redirect(url_for('my_appointments'))

        if appt['status'] != 'CONFIRMED':
            flash("Only confirmed appointments can be rescheduled.", 'warning')
            return redirect(url_for('my_appointments'))

    # Available dates for next 14 days
    available_dates = []
    for day_offset in range(BOOKING_WINDOW_DAYS):
        d = now.date() + timedelta(days=day_offset)
        available_dates.append(d.strftime("%Y-%m-%d"))

    # Smart suggestions for same doctor
    smart_suggestions = get_smart_reschedule_suggestions(
        appt['doctor_id'],
        exclude_date=appt['appointment_date'],
        exclude_time=appt['appointment_time'],
        limit=5
    )

    if request.method == 'POST':
        new_date = request.form.get('new_date', '').strip()
        new_time = request.form.get('new_time', '').strip()

        if not new_date or not new_time:
            flash("Please choose both a new date and a new time slot.", 'danger')
            return render_template('reschedule.html', appt=appt, available_dates=available_dates, suggestions=smart_suggestions)

        # Cannot reschedule to same slot
        if new_date == appt['appointment_date'] and new_time == appt['appointment_time']:
            flash("You selected the same time slot as your current booking.", 'info')
            return render_template('reschedule.html', appt=appt, available_dates=available_dates, suggestions=smart_suggestions)

        # Validate past slot
        if is_slot_in_past(new_date, new_time):
            flash(t('msg_slot_past'), 'danger')
            return render_template('reschedule.html', appt=appt, available_dates=available_dates, suggestions=smart_suggestions)

        # ATOMIC RESCHEDULE: Book new slot first, then retire old slot
        conn = get_db_connection()
        try:
            conn.execute("BEGIN IMMEDIATE")
            cursor = conn.cursor()

            # 1. Check if new slot is currently active
            cursor.execute("""
                SELECT id FROM appointments 
                WHERE doctor_id = ? AND appointment_date = ? AND appointment_time = ? AND status = 'CONFIRMED'
            """, (appt['doctor_id'], new_date, new_time))
            conflict = cursor.fetchone()

            if conflict:
                # Rollback transaction - old booking stays untouched!
                conn.execute("ROLLBACK")
                conn.close()
                flash(t('msg_reschedule_failed'), 'warning')
                fresh_suggestions = get_smart_reschedule_suggestions(appt['doctor_id'], limit=5)
                return render_template(
                    'reschedule.html',
                    appt=appt,
                    available_dates=available_dates,
                    suggestions=fresh_suggestions,
                    conflict_detected=True
                )

            # 2. Insert new appointment preserving family linkage
            new_ref = generate_reference_no()
            now_str = now.strftime("%Y-%m-%d %H:%M:%S")
            cursor.execute("""
                INSERT INTO appointments (
                    reference_no, patient_id, booked_by_user_id, doctor_id, 
                    appointment_date, appointment_time, status, reason, created_at,
                    family_member_id, patient_type
                )
                VALUES (?, ?, ?, ?, ?, ?, 'CONFIRMED', ?, ?, ?, ?)
            """, (
                new_ref, appt['patient_id'], appt.get('booked_by_user_id', user_id), appt['doctor_id'],
                new_date, new_time,
                f"Rescheduled from {appt['reference_no']}. {appt.get('reason') or ''}",
                now_str,
                appt.get('family_member_id'),
                appt.get('patient_type', 'SELF')
            ))
            new_appt_id = cursor.lastrowid

            # 3. Mark old appointment as RESCHEDULED
            cursor.execute("""
                UPDATE appointments 
                SET status = 'RESCHEDULED', rescheduled_to_id = ? 
                WHERE id = ?
            """, (new_appt_id, appointment_id))

            # Commit atomic transaction
            conn.execute("COMMIT")
            conn.close()

            # Simulated SMS for Family Member if applicable
            sms_res = None
            if appt.get('family_member_id'):
                try:
                    sms_res = dispatch_family_member_reschedule_sms(new_appt_id, new_date, new_time)
                except Exception as sms_err:
                    app.logger.warning(f"Simulated reschedule SMS error: {sms_err}")

            # In-App Notifications & Email Dispatch (notify both member and head)
            try:
                mail_ok, mail_err = notify_reschedule_event(
                    new_appt_id, new_date, new_time,
                    appt['appointment_date'], appt['appointment_time'],
                    new_ref, app_logger=app.logger
                )
                if not mail_ok and mail_err:
                    app.logger.warning(f"Reschedule email notification failed: {mail_err}")
                    flash(f"{t('msg_reschedule_email_warning')} ({mail_err})", 'warning')
            except Exception as mail_err:
                app.logger.warning(f"Reschedule email notification failed: {mail_err}")
                flash(f"{t('msg_reschedule_email_warning')} ({mail_err})", 'warning')

            if sms_res:
                flash(f"Appointment rescheduled successfully! 📱 Notification sent to {sms_res['recipient_name']} ({sms_res['recipient_phone']}): '{sms_res['message']}'", 'success')
            else:
                flash(t('msg_reschedule_success'), 'success')

            return redirect(url_for('confirmation', appointment_id=new_appt_id))

        except sqlite3.IntegrityError:
            conn.execute("ROLLBACK")
            conn.close()
            flash(t('msg_reschedule_failed'), 'warning')
            fresh_suggestions = get_smart_reschedule_suggestions(appt['doctor_id'], limit=5)
            return render_template(
                'reschedule.html',
                appt=appt,
                available_dates=available_dates,
                suggestions=fresh_suggestions,
                conflict_detected=True
            )
        except Exception as e:
            conn.execute("ROLLBACK")
            conn.close()
            flash(f"Error during reschedule: {str(e)}", 'danger')
            return render_template('reschedule.html', appt=appt, available_dates=available_dates, suggestions=smart_suggestions)

    return render_template(
        'reschedule.html',
        appt=appt,
        available_dates=available_dates,
        suggestions=smart_suggestions
    )

# ============================================================================
# FAMILY COORDINATION ROUTES
# ============================================================================

@app.route('/family')
@login_required
def family():
    """
    Family Member Management and Family Coordination Dashboard.
    Allows one main user account to manage family members and coordinate healthcare appointments.
    """
    user_id = g.current_user['id']

    # Auto-seed the 3 demonstration sample family members (Lakshmi, Ramesh, Ananya) if none exist
    ensure_demo_family_members(user_id)

    # Managed family members with upcoming appointment status
    managed_family_members = get_user_family_members(user_id)

    with get_db() as conn:
        cursor = conn.cursor()

        # 1. Active Approved Members (mutual links)
        cursor.execute("""
            SELECT fl.id as link_id, fl.relationship, fl.created_at,
                   u.id as member_id, u.full_name, u.email, u.phone
            FROM family_links fl
            JOIN users u ON (
                CASE 
                    WHEN fl.sender_id = ? THEN u.id = fl.receiver_id 
                    ELSE u.id = fl.sender_id 
                END
            )
            WHERE (fl.sender_id = ? OR fl.receiver_id = ?) AND fl.status = 'ACCEPTED'
        """, (user_id, user_id, user_id))
        active_members = [dict(row) for row in cursor.fetchall()]

        # 2. Pending Incoming Invitations (waiting for current user to accept/reject)
        cursor.execute("""
            SELECT fl.id as link_id, fl.relationship, fl.created_at,
                   u.full_name as sender_name, u.email as sender_email, u.phone as sender_phone
            FROM family_links fl
            JOIN users u ON fl.sender_id = u.id
            WHERE fl.receiver_id = ? AND fl.status = 'PENDING'
        """, (user_id,))
        incoming_invites = [dict(row) for row in cursor.fetchall()]

        # 3. Pending Outgoing Invitations (sent by current user, awaiting approval)
        cursor.execute("""
            SELECT fl.id as link_id, fl.relationship, fl.created_at,
                   u.full_name as receiver_name, u.email as receiver_email, u.phone as receiver_phone
            FROM family_links fl
            JOIN users u ON fl.receiver_id = u.id
            WHERE fl.sender_id = ? AND fl.status = 'PENDING'
        """, (user_id,))
        outgoing_invites = [dict(row) for row in cursor.fetchall()]

    return render_template(
        'family.html',
        managed_family_members=managed_family_members,
        active_members=active_members,
        incoming_invites=incoming_invites,
        outgoing_invites=outgoing_invites
    )

@app.route('/family/add', methods=['POST'])
@login_required
def add_family_member():
    """Add a new family member to be managed under current account."""
    user_id = g.current_user['id']
    full_name = request.form.get('full_name', '').strip()
    relationship = request.form.get('relationship', 'Other').strip()
    mobile_number = request.form.get('mobile_number', '').strip()
    age_str = request.form.get('age', '').strip()
    gender = request.form.get('gender', 'Other').strip()

    if not full_name or not mobile_number:
        flash("Full name and mobile number are required.", 'danger')
        return redirect(url_for('family'))

    try:
        age = int(age_str)
        if age < 0 or age > 130:
            raise ValueError()
    except (ValueError, TypeError):
        flash("Please provide a valid age (0 - 130).", 'danger')
        return redirect(url_for('family'))

    now_str = get_current_ist_datetime().strftime("%Y-%m-%d %H:%M:%S")

    with get_db() as conn:
        cursor = conn.cursor()
        cursor.execute("""
            INSERT INTO family_members (user_id, full_name, relationship, mobile_number, age, gender, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?)
        """, (user_id, full_name, relationship, mobile_number, age, gender, now_str))

    flash(f"Family member '{full_name}' ({relationship}) added successfully!", 'success')
    return redirect(url_for('family'))

@app.route('/family/edit/<int:member_id>', methods=['POST'])
@login_required
def edit_family_member(member_id):
    """Edit details of an existing family member."""
    user_id = g.current_user['id']
    full_name = request.form.get('full_name', '').strip()
    relationship = request.form.get('relationship', 'Other').strip()
    mobile_number = request.form.get('mobile_number', '').strip()
    age_str = request.form.get('age', '').strip()
    gender = request.form.get('gender', 'Other').strip()

    if not full_name or not mobile_number:
        flash("Full name and mobile number are required.", 'danger')
        return redirect(url_for('family'))

    try:
        age = int(age_str)
        if age < 0 or age > 130:
            raise ValueError()
    except (ValueError, TypeError):
        flash("Please provide a valid age (0 - 130).", 'danger')
        return redirect(url_for('family'))

    with get_db() as conn:
        cursor = conn.cursor()
        cursor.execute("SELECT id FROM family_members WHERE id = ? AND user_id = ?", (member_id, user_id))
        if not cursor.fetchone():
            flash("Family member not found or permission denied.", 'danger')
            return redirect(url_for('family'))

        cursor.execute("""
            UPDATE family_members
            SET full_name = ?, relationship = ?, mobile_number = ?, age = ?, gender = ?
            WHERE id = ? AND user_id = ?
        """, (full_name, relationship, mobile_number, age, gender, member_id, user_id))

    flash(f"Family member '{full_name}' updated successfully!", 'success')
    return redirect(url_for('family'))

@app.route('/family/delete/<int:member_id>', methods=['POST'])
@login_required
def delete_family_member(member_id):
    """Remove a family member from user's managed list."""
    user_id = g.current_user['id']
    with get_db() as conn:
        cursor = conn.cursor()
        cursor.execute("SELECT full_name FROM family_members WHERE id = ? AND user_id = ?", (member_id, user_id))
        mem = cursor.fetchone()
        if not mem:
            flash("Family member not found or permission denied.", 'danger')
            return redirect(url_for('family'))

        name = mem['full_name']
        cursor.execute("DELETE FROM family_members WHERE id = ? AND user_id = ?", (member_id, user_id))

    flash(f"Family member '{name}' removed successfully.", 'info')
    return redirect(url_for('family'))

@app.route('/family/seed-demo', methods=['POST'])
@login_required
def seed_demo_family_members_route():
    """Load sample family members (Lakshmi - Mother, Ramesh - Father, Ananya - Sister) for demonstration."""
    user_id = g.current_user['id']
    sample_members = [
        ("Lakshmi", "Mother", "9876543220", 58, "Female"),
        ("Ramesh", "Father", "9876543210", 62, "Male"),
        ("Ananya", "Sister", "9876543221", 26, "Female")
    ]
    now_str = get_current_ist_datetime().strftime("%Y-%m-%d %H:%M:%S")
    with get_db() as conn:
        cursor = conn.cursor()
        for name, rel, mob, age, gen in sample_members:
            cursor.execute("SELECT id FROM family_members WHERE user_id = ? AND full_name = ?", (user_id, name))
            if not cursor.fetchone():
                cursor.execute("""
                    INSERT INTO family_members (user_id, full_name, relationship, mobile_number, age, gender, created_at)
                    VALUES (?, ?, ?, ?, ?, ?, ?)
                """, (user_id, name, rel, mob, age, gen, now_str))

    flash("Sample demo family members (Lakshmi – Mother, Ramesh – Father, Ananya – Sister) loaded successfully!", 'success')
    return redirect(url_for('family'))

@app.route('/family/invite', methods=['POST'])
@login_required
def send_family_invite():
    """Send family link invite by email or phone."""
    sender_id = g.current_user['id']
    contact_input = request.form.get('contact', '').strip().lower()
    relationship = request.form.get('relationship', 'Family').strip()

    if not contact_input:
        flash("Please enter an email or phone number.", 'warning')
        return redirect(url_for('family'))

    with get_db() as conn:
        cursor = conn.cursor()
        # Find recipient
        cursor.execute("SELECT * FROM users WHERE email = ? OR phone = ?", (contact_input, contact_input))
        recipient = cursor.fetchone()

        if not recipient:
            flash(t('msg_invite_user_not_found'), 'danger')
            return redirect(url_for('family'))

        recipient_id = recipient['id']

        if recipient_id == sender_id:
            flash(t('msg_invite_self_error'), 'warning')
            return redirect(url_for('family'))

        # Check existing relationship
        cursor.execute("""
            SELECT id, status FROM family_links 
            WHERE (sender_id = ? AND receiver_id = ?) OR (sender_id = ? AND receiver_id = ?)
        """, (sender_id, recipient_id, recipient_id, sender_id))
        existing_link = cursor.fetchone()

        now_str = get_current_ist_datetime().strftime("%Y-%m-%d %H:%M:%S")

        if existing_link:
            status = existing_link['status']
            if status in ('ACCEPTED', 'PENDING'):
                flash(t('msg_invite_already_exists'), 'info')
                return redirect(url_for('family'))
            elif status in ('REVOKED', 'REJECTED'):
                # Reactivate as fresh pending invite
                cursor.execute("""
                    UPDATE family_links 
                    SET sender_id = ?, receiver_id = ?, relationship = ?, status = 'PENDING', updated_at = ?
                    WHERE id = ?
                """, (sender_id, recipient_id, relationship, now_str, existing_link['id']))
                flash(t('msg_invite_sent'), 'success')
                return redirect(url_for('family'))

        # Create new link
        cursor.execute("""
            INSERT INTO family_links (sender_id, receiver_id, relationship, status, created_at, updated_at)
            VALUES (?, ?, ?, 'PENDING', ?, ?)
        """, (sender_id, recipient_id, relationship, now_str, now_str))

    flash(t('msg_invite_sent'), 'success')
    return redirect(url_for('family'))

@app.route('/family/respond/<int:link_id>', methods=['POST'])
@login_required
def respond_family_invite(link_id):
    """Accept or reject an incoming family invitation."""
    user_id = g.current_user['id']
    action = request.form.get('action')  # 'accept' or 'reject'
    now_str = get_current_ist_datetime().strftime("%Y-%m-%d %H:%M:%S")

    with get_db() as conn:
        cursor = conn.cursor()
        cursor.execute("SELECT * FROM family_links WHERE id = ?", (link_id,))
        link = cursor.fetchone()

        if not link or link['receiver_id'] != user_id or link['status'] != 'PENDING':
            flash("Invalid or expired invitation.", 'danger')
            return redirect(url_for('family'))

        new_status = 'ACCEPTED' if action == 'accept' else 'REJECTED'
        cursor.execute("""
            UPDATE family_links 
            SET status = ?, updated_at = ? 
            WHERE id = ?
        """, (new_status, now_str, link_id))

    if action == 'accept':
        flash(t('msg_invite_accepted'), 'success')
    else:
        flash(t('msg_invite_rejected'), 'info')

    return redirect(url_for('family'))

@app.route('/family/revoke/<int:link_id>', methods=['POST'])
@login_required
def revoke_family_link(link_id):
    """Revoke an active family relationship."""
    user_id = g.current_user['id']
    now_str = get_current_ist_datetime().strftime("%Y-%m-%d %H:%M:%S")

    with get_db() as conn:
        cursor = conn.cursor()
        cursor.execute("SELECT * FROM family_links WHERE id = ?", (link_id,))
        link = cursor.fetchone()

        if not link or (link['sender_id'] != user_id and link['receiver_id'] != user_id):
            flash("Permission denied to revoke this link.", 'danger')
            return redirect(url_for('family'))

        cursor.execute("""
            UPDATE family_links 
            SET status = 'REVOKED', updated_at = ? 
            WHERE id = ?
        """, (now_str, link_id))

    flash(t('msg_invite_revoked'), 'success')
    return redirect(url_for('family'))

# ============================================================================
# IN-APP NOTIFICATIONS & DIAGNOSTICS ROUTES
# ============================================================================

@app.route('/notifications')
@login_required
def notifications_page():
    """
    In-app notifications and simulated SMS messages stored in SQLite database.
    Displays notifications in the user's active language with SMS filtering.
    """
    user_id = g.current_user['id']
    notifications = get_user_notifications(user_id)
    notif_filter = request.args.get('filter', 'all')  # 'all', 'sms', 'app'

    if notif_filter == 'sms':
        filtered = [n for n in notifications if n.get('channel') == 'SMS']
    elif notif_filter == 'app':
        filtered = [n for n in notifications if n.get('channel') != 'SMS']
    else:
        filtered = notifications

    sms_count = sum(1 for n in notifications if n.get('channel') == 'SMS')
    app_count = sum(1 for n in notifications if n.get('channel') != 'SMS')

    return render_template(
        'notifications.html',
        notifications=filtered,
        all_count=len(notifications),
        sms_count=sms_count,
        app_count=app_count,
        notif_filter=notif_filter
    )

@app.route('/notifications/read-all', methods=['POST'])
@login_required
def notifications_read_all():
    """Mark all notifications for current user as read."""
    user_id = g.current_user['id']
    mark_all_notifications_read(user_id)
    flash(t('btn_mark_all_read'), 'success')
    return redirect(url_for('notifications_page'))

@app.route('/notifications/<int:notification_id>/read', methods=['POST'])
@login_required
def notifications_read_one(notification_id):
    """Mark single notification as read."""
    user_id = g.current_user['id']
    mark_notification_read(notification_id, user_id)
    return redirect(url_for('notifications_page'))

@app.route('/test-email', methods=['GET', 'POST'])
def test_email_page():
    """
    Diagnostic page to test Gmail SMTP setup and Google App Password.
    Shows exact error if sending fails.
    """
    gmail_address, gmail_app_password, smtp_host, smtp_port = get_smtp_credentials()
    configured = is_email_configured()

    default_recipient = ''
    if getattr(g, 'current_user', None) and g.current_user.get('email'):
        default_recipient = g.current_user['email']
    elif gmail_address:
        default_recipient = gmail_address

    if request.method == 'POST':
        recipient = request.form.get('recipient', '').strip()
        if not recipient:
            flash("Please enter a recipient email address.", 'danger')
            return redirect(url_for('test_email_page'))

        try:
            send_test_email(recipient)
            flash(f"✓ Test email successfully sent to {recipient} via Gmail SMTP!", 'success')
        except Exception as err:
            app.logger.warning(f"Test email failed: {err}")
            flash(f"✕ Email dispatch failed: {err}", 'danger')

        return redirect(url_for('test_email_page'))

    return render_template(
        'test_email.html',
        smtp_host=smtp_host,
        smtp_port=smtp_port,
        gmail_address=gmail_address,
        is_configured=configured,
        has_password=bool(gmail_app_password),
        default_recipient=default_recipient
    )

@app.route('/api/test-email', methods=['GET', 'POST'])
def api_test_email():
    """
    API endpoint to send a test email to verify Gmail SMTP setup.
    Accepts recipient address via query parameter 'to'/'email',
    JSON payload, or form data.
    """
    recipient = None
    if request.method == 'POST':
        if request.is_json:
            data = request.get_json(silent=True) or {}
            recipient = data.get('to') or data.get('email') or data.get('recipient')
        if not recipient:
            recipient = request.form.get('to') or request.form.get('email') or request.form.get('recipient')

    if not recipient:
        recipient = request.args.get('to') or request.args.get('email') or request.args.get('recipient')

    if not recipient:
        if getattr(g, 'current_user', None) and g.current_user.get('email'):
            recipient = g.current_user['email']
        else:
            email_user, _, _, _ = get_smtp_credentials()
            recipient = email_user

    if not recipient:
        return jsonify({
            'success': False,
            'status': 'error',
            'error': 'Missing recipient email address. Provide ?to=user@example.com or JSON {"to": "user@example.com"}.'
        }), 400

    try:
        app.logger.info(f"API sending test email to: {recipient}")
        send_test_email(recipient)
        app.logger.info(f"API test email successfully sent to: {recipient}")
        return jsonify({
            'success': True,
            'status': 'success',
            'message': f"Test email successfully sent to {recipient} via Gmail SMTP.",
            'recipient': recipient
        }), 200
    except Exception as err:
        app.logger.warning(f"API test email to {recipient} failed: {err}")
        return jsonify({
            'success': False,
            'status': 'error',
            'error': str(err),
            'message': f"Failed to send test email to {recipient}: {str(err)}",
            'recipient': recipient
        }), 200

# ============================================================================
# API ENDPOINTS (AJAX Slot Inspection & Smart Suggestions)
# ============================================================================

@app.route('/api/slots/<int:doctor_id>')
def api_doctor_slots(doctor_id):
    """Return JSON slots for doctor on a given date."""
    target_date = request.args.get('date')
    if not target_date:
        target_date = get_current_ist_datetime().strftime("%Y-%m-%d")
    slots = get_doctor_slots(doctor_id, target_date)
    return jsonify({'date': target_date, 'slots': slots})

@app.route('/api/smart-suggestions/<int:doctor_id>')
def api_smart_suggestions(doctor_id):
    """Return JSON smart reschedule suggestions for doctor."""
    suggestions = get_smart_reschedule_suggestions(doctor_id, limit=6)
    return jsonify({'doctor_id': doctor_id, 'suggestions': suggestions})

# ============================================================================
# ERROR HANDLERS
# ============================================================================

@app.errorhandler(403)
def forbidden(e):
    return render_template('base.html', content_error="403 - Forbidden: Unauthorized Access Attempt Blocked"), 403

@app.errorhandler(404)
def not_found(e):
    return render_template('base.html', content_error="404 - Requested Resource Not Found"), 404

@app.errorhandler(500)
def server_error(e):
    return render_template('base.html', content_error="500 - Internal Server Error"), 500

if __name__ == '__main__':
    # Start app on port 5000 with one command
    print("MediConnect Server starting on http://localhost:5000 ...")
    app.run(host='0.0.0.0', port=5000, debug=False)

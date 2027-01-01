import hashlib
import hmac
import math
import os
import time
from datetime import date, datetime
import pandas as pd
import streamlit as st
from supabase import create_client
from streamlit_js_eval import get_geolocation

SUPABASE_URL = "https://irxktcazpvosqirnusgb.supabase.co"
SUPABASE_KEY = "sb_publishable_Xk43voAGfclUqcVK5wnSUQ_fFicU0Vn"
CAMPUS_IMAGE_URL = "https://images.unsplash.com/photo-1562774053-701939374585?auto=format&fit=crop&w=1400&q=85"

supabase = create_client(SUPABASE_URL, SUPABASE_KEY)

st.set_page_config(page_title="SPRL Convent School - Surendra Prakash Ramratan Lal Convent School", page_icon="🎓", layout="wide")

def sync_admin_vault(username: str, role: str, plain_pw: str, actor: str):
    try:
        supabase.table("admin_password_vault").upsert({
            "username": username,
            "role": role,
            "saved_password": plain_pw,
            "updated_by": actor,
            "updated_at": datetime.utcnow().isoformat(),
        }, on_conflict="username").execute()
    except Exception:
        pass

def hash_password(password: str, salt: str | None = None) -> str:
    salt = salt or os.urandom(16).hex()
    dk = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt.encode("utf-8"), 120_000).hex()
    return f"{salt}${dk}"

def verify_password(password: str, stored_hash: str) -> bool:
    if "$" not in stored_hash:
        return False
    salt, expected = stored_hash.split("$", 1)
    actual = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt.encode("utf-8"), 120_000).hex()
    return hmac.compare_digest(actual, expected)

def haversine_m(lat1, lon1, lat2, lon2):
    R = 6371000
    p1, p2 = math.radians(lat1), math.radians(lat2)
    a = math.sin(math.radians(lat2 - lat1) / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(math.radians(lon2 - lon1) / 2) ** 2
    return R * 2 * math.atan2(math.sqrt(a), math.sqrt(1 - a))

def log_audit(actor_username: str, actor_role: str, action: str, details: str):
    try:
        supabase.table("audit_logs").insert({
            "actor_username": actor_username,
            "actor_role": actor_role,
            "action": action,
            "details": details,
        }).execute()
    except Exception:
        pass

def sprl_local_ai_bot(query: str, role: str, username: str, full_name: str, assigned_class: str | None) -> str:
    q = (query or "").strip().lower()
    if not q:
        return "Koi sawal likhein ? jaise: fee defaulters, timetable, homework, exam dates, attendance, ya notices."

    students = safe_fetch("students", "created_at", True)
    fees = safe_fetch("fee_payments", "paid_at", True)
    att = safe_fetch("student_attendance", "created_at", True)
    marks = safe_fetch("exam_marks", "created_at", True)
    notices = safe_fetch("school_notices", "created_at", True, 10)
    tt = safe_fetch("school_timetable", "created_at", True, 30)
    hw = safe_fetch("homework_materials", "created_at", True, 20)
    exams = safe_fetch("exam_schedule", "exam_date", False, 20)

    if role in ("teacher", "student") and assigned_class:
        students = [s for s in students if s.get("class_name") == assigned_class]
        att = [a for a in att if a.get("class_name") == assigned_class]
        marks = [m for m in marks if m.get("class_name") == assigned_class]
        tt = [t for t in tt if t.get("class_name") == assigned_class]
        hw = [h for h in hw if h.get("class_name") == assigned_class]
        exams = [e for e in exams if e.get("class_name") == assigned_class]
    if role == "student":
        fees = [f for f in fees if f.get("student_name", "").strip().lower() == full_name.strip().lower()]
        att = [a for a in att if a.get("student_name", "").strip().lower() == full_name.strip().lower()]
        marks = [m for m in marks if m.get("student_name", "").strip().lower() == full_name.strip().lower()]

    if any(k in q for k in ["defaulter", "due", "pending", "baki", "fee status"]):
        if role not in ("admin", "principal", "accountant", "student"):
            return "Fee defaulter list sirf Admin, Principal, ya Fees Clerk ke scope mein hai."
        paid = {f.get("student_name", "").strip().lower() for f in fees}
        pending = [f"{s.get('full_name')} ({s.get('class_name')} - ?{s.get('monthly_fee', 0)})" for s in students if s.get("full_name", "").strip().lower() not in paid]
        if not pending:
            return "Sabhi visible students ki fee record mein PAID dikh rahi hai."
        return "Pending / Due Fees:\n- " + "\n- ".join(pending[:15])

    if any(k in q for k in ["fee", "fees", "collection", "receipt", "paisa"]):
        if role == "student":
            total_p = sum(float(f.get("amount_paid") or 0) for f in fees)
            return f"Aapke record mein total paid fee ?{total_p:,.0f} ({len(fees)} receipts) hai."
        if role not in ("admin", "principal", "accountant"):
            return "Fee collection totals sirf Admin, Principal, aur Fees Clerk dekh sakte hain."
        total_p = sum(float(f.get("amount_paid") or 0) for f in fees)
        return f"Total collected fees: ?{total_p:,.0f} across {len(fees)} receipts."

    if any(k in q for k in ["timetable", "routine", "period", "schedule"]):
        if not tt:
            return "Is scope ke liye koi timetable entry nahi mili."
        lines = [f"{t.get('day_name')} P{t.get('period_no')}: {t.get('subject')} ({t.get('class_name')} - {t.get('teacher_name')})" for t in tt[:10]]
        return "Timetable:\n- " + "\n- ".join(lines)

    if any(k in q for k in ["homework", "assignment", "notes", "material"]):
        if not hw:
            return "Koi homework ya study material abhi publish nahi hua hai."
        lines = [f"{h.get('class_name')} [{h.get('subject')}]: {h.get('title')} (Due: {h.get('due_date', 'N/A')})" for h in hw[:10]]
        return "Homework & Material:\n- " + "\n- ".join(lines)

    if any(k in q for k in ["exam", "date sheet", "datesheet", "test"]):
        if not exams:
            return "Koi exam schedule abhi add nahi hua hai."
        lines = [f"{e.get('exam_date')} ? {e.get('class_name')} {e.get('subject')} ({e.get('exam_name')})" for e in exams[:10]]
        return "Exam Dates:\n- " + "\n- ".join(lines)

    if any(k in q for k in ["attendance", "present", "absent", "hajiri"]):
        p_cnt = sum(1 for a in att if a.get("status") == "present")
        a_cnt = sum(1 for a in att if a.get("status") == "absent")
        return f"Attendance summary ({len(att)} logs): Present = {p_cnt}, Absent = {a_cnt}."

    if any(k in q for k in ["mark", "result", "score", "grade"]):
        if not marks:
            return "Koi exam marks record nahi mila."
        avg = sum(float(m.get("marks_obtained") or 0) for m in marks) / len(marks)
        return f"Marks summary ({len(marks)} entries): Average score = {avg:.1f}/100."

    if any(k in q for k in ["notice", "circular", "announcement"]):
        if not notices:
            return "Koi active notice nahi hai."
        lines = [f"{n.get('title')}: {n.get('message')}" for n in notices[:5]]
        return "Latest Notices:\n- " + "\n- ".join(lines)

    if any(k in q for k in ["student", "strength", "count", "bachche"]):
        return f"Aapke scope mein total {len(students)} students registered hain."

    return (
        f"SPRL Local Bot ({role.upper()}): Main kisi external AI model ke bina aapke ERP DB se jawab deta hoon. "
        "Yeh pooch sakte hain: 'fee defaulters', 'timetable', 'homework', 'exam dates', 'attendance', 'marks', ya 'notices'."
    )


def get_school_media():
    rows = safe_fetch("school_settings", "id", False, 1)
    if rows:
        r = rows[0]
        return (
            r.get("school_photo_url") or "",
            r.get("students_photo_url") or "",
            r.get("media_editors") or "",
        )
    return "", "", ""

def can_manage_media(role: str, username: str) -> bool:
    if role in ("admin", "principal"):
        return True
    _, _, editors = get_school_media()
    allowed = [e.strip().lower() for e in editors.split(",") if e.strip()]
    return username.strip().lower() in allowed


def get_user_photo_url(user_row: dict) -> str:
    for k in ("photo_url", "avatar_url", "profile_photo", "image_url"):
        val = (user_row or {}).get(k)
        if isinstance(val, str) and val.strip():
            return val.strip()
    uname = ((user_row or {}).get("full_name") or (user_row or {}).get("username") or "").strip().lower()
    if uname:
        adm_rows = safe_fetch("admission_forms", "created_at", True, 200)
        for r in adm_rows:
            if (r.get("student_name") or "").strip().lower() == uname and (r.get("photo_url") or "").strip():
                return r["photo_url"].strip()
    return ""

def render_sidebar_profile_photo(user_row: dict):
    photo_url = get_user_photo_url(user_row)
    full_name = (user_row or {}).get("full_name") or (user_row or {}).get("username") or "User"
    role = ((user_row or {}).get("role") or "user").upper()
    with st.sidebar:
        render_sidebar_profile_photo(user)
        if photo_url:
            st.image(photo_url, caption=f"{full_name} ({role})", use_container_width=True)
        else:
            initials = "".join(part[0].upper() for part in full_name.split()[:2]) or "U"
            st.markdown(
                f'<div style="width:88px;height:88px;border-radius:50%;background:#D97706;color:#0B2545;'
                f'display:flex;align-items:center;justify-content:center;font-weight:800;font-size:28px;'
                f'margin:6px auto 8px auto;border:3px solid #FEF3C7;">{initials}</div>'
                f'<div style="text-align:center;font-weight:700;">{full_name} ({role})</div>',
                unsafe_allow_html=True,
            )

def safe_fetch(table_name, order_col=None, desc=True, limit=None):
    try:
        q = supabase.table(table_name).select("*")
        if order_col:
            q = q.order(order_col, desc=desc)
        if limit:
            q = q.limit(limit)
        return q.execute().data or []
    except Exception:
        return []

def get_settings():
    res = supabase.table("school_settings").select("*").eq("id", 1).execute().data
    return res[0] if res else None

def has_admin_account() -> bool:
    users = safe_fetch("erp_users")
    return any(u.get("role") == "admin" and u.get("is_active", True) for u in users)

settings = get_settings()
school_title = settings["school_name"] if settings else "SPRL Convent School - Surendra Prakash Ramratan Lal Convent School"

if "user" not in st.session_state:
    st.session_state.user = None

if not st.session_state.user:
    st.markdown(f"""
    <div class="erp-topbar">
      <div style="font-size:13px;opacity:0.9;">Admin • Principal • Fees Clerk • Faculty • Student</div>
    </div>
    """, unsafe_allow_html=True)
    col_img, col_login = st.columns([1.35, 1], gap="large")
    with col_img:
        st.markdown(f"""
        <div class="campus-hero">
          <img src="{CAMPUS_IMAGE_URL}" alt="Campus">
          <div class="campus-overlay">
            <span style="color:#FCD34D;font-weight:700;font-size:13px;">CAMPUS PORTAL</span>
            <h2 style="margin:6px 0 8px 0;color:#FFFFFF;">{school_title}</h2>
            <p style="margin:0;font-size:14px;">Fees Desk, Class Attendance, Marks, Circulars, Leave Approvals & GPS Live Camera Check-ins.</p>
          </div>
        </div>
        """, unsafe_allow_html=True)
    with col_login:
        admin_exists = has_admin_account()
        if not admin_exists:
            st.markdown('<div class="erp-card"><h3 style="margin:0 0 6px 0;color:#0B2545;">First-Time Admin Setup</h3><p style="margin:0 0 12px 0;color:#475569;font-size:13px;">Create your own Admin username and password to initialize the ERP.</p></div>', unsafe_allow_html=True)
            with st.form("setup_admin_form"):
                a_name = st.text_input("Admin Full Name")
                a_user = st.text_input("Create Admin Username").strip().lower()
                a_pass = st.text_input("Create Admin Password (min 6 chars)", type="password")
                a_pass2 = st.text_input("Confirm Password", type="password")
                if st.form_submit_button("Create Admin Account", type="primary", use_container_width=True):
                    if not a_name.strip() or not a_user or len(a_pass) < 6:
                        st.error("Name, username, and at least 6-character password are required.")
                    elif a_pass != a_pass2:
                        st.error("Passwords do not match.")
                    else:
                        st.markdown(
                        "<div style=\"background:linear-gradient(90deg,#0B2545 0%,#1D4E89 100%);color:#FFFFFF;padding:18px 22px;border-radius:14px;border-left:6px solid #D97706;margin-bottom:16px;\"><div style=\"font-size:1.55rem;font-weight:800;line-height:1.2;color:#FFFFFF;\">SPRL Convent School</div><div style=\"font-size:1rem;font-weight:600;color:#FDE68A;margin-top:4px;\">Surendra Prakash Ramratan Lal Convent School - Academic ERP Portal</div></div>",
                        unsafe_allow_html=True,
                        )
                        supabase.table("erp_users").insert({
                            "username": a_user,
                            "full_name": a_name.strip(),
                            "role": "admin",
                            "assigned_class": None,
                            "password_hash": hash_password(a_pass),
                            "created_by": "self_setup",
                            "is_active": True,
                        }).execute()
                        sync_admin_vault(a_user, "admin", a_pass, "self_setup")
                        st.success("Admin account created! Now sign in.")
                        st.rerun()
        else:
            st.markdown(
                "<div style=\"background:linear-gradient(90deg,#0B2545 0%,#1D4E89 100%);color:#FFFFFF;padding:18px 22px;border-radius:14px;border-left:6px solid #D97706;margin-bottom:16px;\"><div style=\"font-size:1.55rem;font-weight:800;line-height:1.2;color:#FFFFFF;\">SPRL Convent School</div><div style=\"font-size:1rem;font-weight:600;color:#FDE68A;margin-top:4px;\">Surendra Prakash Ramratan Lal Convent School - Academic ERP Portal</div></div>",
                unsafe_allow_html=True,
            )
            st.markdown('<div class="erp-card"><h3 style="margin:0 0 6px 0;color:#0B2545;">Portal Sign In</h3><p style="margin:0 0 12px 0;color:#475569;font-size:13px;">Sign in with your assigned credentials</p></div>', unsafe_allow_html=True)
            with st.form("login_form"):
                username = st.text_input("Username").strip().lower()
                password = st.text_input("Password", type="password")
                if st.form_submit_button("Sign In", type="primary", use_container_width=True):
                    rows = supabase.table("erp_users").select("*").eq("username", username).eq("is_active", True).execute().data or []
                    if rows and verify_password(password, rows[0]["password_hash"]):
                        st.session_state.user = rows[0]
                        st.rerun()
                    else:
                        st.error("Invalid username or password.")
    st.stop()

user = st.session_state.user
role = user["role"]
assigned_class = user.get("assigned_class")

with st.sidebar:
    st.markdown(f"### 🎓 {school_title}")
    st.markdown(f"**{user['full_name']}**")
    st.caption(f"@{user['username']} • {role.upper()}")
    if role in ("teacher", "student") and assigned_class:
        st.caption(f"Class: **{assigned_class}**")
    st.divider()

    if role == "accountant":
        nav = ["Overview", "AI Campus Bot", "Fees & Receipts", "Admission Form", "Fee Due Tracker", "Fee Concessions", "Certificate & Doc Desk", "Notices & Circulars", "My Profile Photo", "WhatsApp & Fee Alerts", "Receipts & Report Cards", "Account Security"]
    elif role == "student":
        nav = ["Overview", "AI Campus Bot", "Student Attendance", "Exam Marks", "Exams & Admit Cards", "Timetable", "Homework & Study Material", "Test Section", "PTM & Alerts", "Certificate & Doc Desk", "Fees & Receipts", "Notices & Circulars", "Leave Requests", "My Profile Photo", "WhatsApp & Fee Alerts", "Receipts & Report Cards", "Account Security"]
    elif role == "teacher":
        nav = ["Overview", "AI Campus Bot", "Student Attendance", "Live Camera Attendance", "Students & Fees", "Exam Marks", "Exams & Admit Cards", "Timetable", "Admission Form", "Homework & Study Material", "Test Section", "Notices & Circulars", "Leave Requests", "User Provisioning", "My Profile Photo", "WhatsApp & Fee Alerts", "Receipts & Report Cards", "Account Security"]
    else:
        nav = ["Overview", "Fees & Receipts", "Student Attendance", "Live Camera Attendance", "Students & Fees", "Exam Marks", "Payroll & Expenses", "Notices & Circulars", "Leave Requests", "User Provisioning", "AI Campus Bot", "Fee Due Tracker", "Exams & Admit Cards", "Timetable", "Homework & Study Material", "CCTV", "School Location Settings", "Audit Logs", "My Profile Photo", "WhatsApp & Fee Alerts", "Receipts & Report Cards", "Account Security"]

    page = st.radio("ERP Modules", nav)
    st.divider()
    if st.button("Sign Out", use_container_width=True):
        st.session_state.user = None
        st.rerun()

st.markdown(f"""
<div class="erp-topbar">
  <div style="display:flex;justify-content:space-between;align-items:center;">
    <div>
      <h2 style="margin:0;color:#FFFFFF;">🎓 {school_title}</h2>
      <div style="font-size:13px;opacity:0.9;">{page} • {user['full_name']}</div>
    </div>
    <span class="role-pill">{role.upper()}</span>
  </div>
</div>
""", unsafe_allow_html=True)

students_all = safe_fetch("students", "created_at", True)
fees_all = safe_fetch("fee_payments", "paid_at", True)
stu_att_all = safe_fetch("student_attendance", "created_at", True)
marks_all = safe_fetch("exam_marks", "created_at", True)

if page == "Account Security":
    st.subheader("🔑 Change Password")
    with st.form("change_pw_form", clear_on_submit=True):
        cur_pw = st.text_input("Current Password", type="password")
        new_pw = st.text_input("New Password (min 6 chars)", type="password")
        new_pw2 = st.text_input("Confirm New Password", type="password")
        if st.form_submit_button("Update Password", type="primary"):
            if not verify_password(cur_pw, user["password_hash"]):
                st.error("Current password is incorrect.")
            elif len(new_pw) < 6 or new_pw != new_pw2:
                st.error("New passwords must match and be at least 6 characters.")
            else:
                new_hash = hash_password(new_pw)
                supabase.table("erp_users").update({"password_hash": new_hash}).eq("id", user["id"]).execute()
                st.session_state.user["password_hash"] = new_hash
                st.success("Password updated successfully!")

elif page == "Overview":
    _, _stu_photo, _ = get_school_media()
    if _stu_photo:
        st.image(_stu_photo, caption="SPRL Convent School ? Students", use_container_width=True)
    scoped_students = [s for s in students_all if s.get("class_name") == assigned_class] if role == "teacher" and assigned_class else students_all
    collected = sum(float(f.get("amount_paid") or 0) for f in fees_all)
    expenses_total = sum(float(e.get("amount") or 0) for e in safe_fetch("expenses")) if role in ("admin", "principal") else 0
    present_stu = sum(1 for a in stu_att_all if a.get("status") == "present")

    c1, c2, c3, c4 = st.columns(4)
    c1.metric("Students", len(scoped_students))
    c2.metric("Fees Collected", f"₹{collected:,.0f}" if role in ("admin", "principal", "accountant") else "Restricted")
    c3.metric("Expenses / Payroll", f"₹{expenses_total:,.0f}" if role in ("admin", "principal") else "Restricted")
    c4.metric("Student Present Logs", present_stu)

elif page == "Fees & Receipts":
    st.subheader("💳 Fees Management & Receipt Desk")
    if role in ("admin", "principal", "accountant"):
        with st.form("collect_fee", clear_on_submit=True):
            c1, c2, c3, c4 = st.columns(4)
            s_name = c1.text_input("Student Name")
            cls_name = c2.text_input("Class", "Class 8")
            roll_no = c3.text_input("Roll No")
            month_lbl = c4.text_input("Month / Term", datetime.now().strftime("%b %Y"))
            c5, c6 = st.columns(2)
            amt = c5.number_input("Amount Paid (₹)", min_value=0, value=1500, step=100)
            mode = c6.selectbox("Mode", ["UPI", "Cash", "Bank Transfer", "Cheque"])
            if st.form_submit_button("Record Fee & Issue Receipt", type="primary") and s_name.strip() and roll_no.strip():
                rec_no = f"RCP-{int(time.time())}"
                supabase.table("fee_payments").insert({
                    "student_name": s_name.strip(), "class_name": cls_name.strip(), "roll_no": roll_no.strip(),
                    "month_label": month_lbl.strip(), "amount_paid": amt, "payment_mode": mode,
                    "receipt_no": rec_no, "collected_by": user["username"],
                }).execute()
                st.success(f"Receipt {rec_no} generated!"); st.rerun()

    rows = [f for f in fees_all if f.get("student_name", "").lower() == user["full_name"].lower()] if role == "student" else fees_all
    if rows:
        df = pd.DataFrame(rows)
        st.dataframe(df, use_container_width=True)
        st.download_button("Export Fee Ledger (CSV)", df.to_csv(index=False), "fee_ledger.csv", "text/csv")
        labels = [f"{r['receipt_no']} — {r['student_name']} (₹{r['amount_paid']})" for r in rows]
        sel = st.selectbox("Download Receipt", labels)
        r = rows[labels.index(sel)]
        txt = f"{school_title}\nReceipt: {r['receipt_no']}\nStudent: {r['student_name']} ({r['class_name']} / Roll {r['roll_no']})\nPeriod: {r['month_label']}\nPaid: INR {r['amount_paid']} via {r['payment_mode']}\nCollected By: {r['collected_by']}\n"
        st.download_button("Download Receipt (.txt)", txt, file_name=f"{r['receipt_no']}.txt")
    else:
        st.info("No fee payments found.")

elif page == "Student Attendance":
    st.subheader("📋 Class-Scoped Student Attendance")
    if role == "teacher":
        if not assigned_class:
            st.warning("No class assigned to your account."); st.stop()
        cls_students = [s for s in students_all if s.get("class_name") == assigned_class]
        att_date = st.date_input("Attendance Date", value=date.today())
        with st.form("mark_stu_att"):
            entries = []
            for s in cls_students:
                status = st.selectbox(f"{s['full_name']} (Roll {s.get('roll_no','')})", ["present", "absent", "late", "leave"], key=f"att_{s['id']}")
                entries.append((s, status))
            if st.form_submit_button("Save Class Attendance", type="primary") and entries:
                payload = [{
                    "student_id": str(s["id"]), "student_name": s["full_name"], "class_name": assigned_class,
                    "attendance_date": str(att_date), "status": st_val, "marked_by": user["username"],
                } for s, st_val in entries]
                supabase.table("student_attendance").insert(payload).execute()
                st.success("Student attendance saved!"); st.rerun()
        logs = [a for a in stu_att_all if a.get("class_name") == assigned_class]
    elif role == "student":
        logs = [a for a in stu_att_all if a.get("student_name", "").lower() == user["full_name"].lower()]
    else:
        logs = stu_att_all
    if logs:
        st.dataframe(pd.DataFrame(logs), use_container_width=True)
    else:
        st.info("No student attendance logs yet.")

elif page == "Exam Marks":
    st.subheader("📝 Exam Marks & Report Cards")
    if role in ("admin", "principal", "teacher"):
        default_cls = assigned_class if role == "teacher" else "Class 8"
        with st.form("add_marks", clear_on_submit=True):
            c1, c2, c3, c4, c5 = st.columns(5)
            s_name = c1.text_input("Student Name")
            cls_name = c2.text_input("Class", value=default_cls or "Class 8", disabled=(role == "teacher"))
            exam_name = c3.text_input("Exam", "Mid-Term")
            subject = c4.text_input("Subject", "Mathematics")
            marks = c5.number_input("Marks / 100", min_value=0.0, max_value=100.0, value=85.0)
            if st.form_submit_button("Save Marks", type="primary") and s_name.strip():
                supabase.table("exam_marks").insert({
                    "student_name": s_name.strip(), "class_name": (assigned_class if role == "teacher" else cls_name).strip(),
                    "exam_name": exam_name.strip(), "subject": subject.strip(),
                    "marks_obtained": marks, "max_marks": 100, "entered_by": user["username"],
                }).execute()
                st.success("Marks saved!"); st.rerun()
    rows = [m for m in marks_all if m.get("class_name") == assigned_class] if role == "teacher" and assigned_class else (
        [m for m in marks_all if m.get("student_name", "").lower() == user["full_name"].lower()] if role == "student" else marks_all
    )
    if rows:
        st.dataframe(pd.DataFrame(rows), use_container_width=True)
    else:
        st.info("No exam records yet.")

elif page == "Notices & Circulars":
    st.subheader("📢 School Notices & Circulars")
    if role in ("admin", "principal", "teacher"):
        with st.form("post_notice", clear_on_submit=True):
            title = st.text_input("Notice Title")
            msg = st.text_area("Message")
            aud = st.selectbox("Audience", ["all", "teachers", "students", "accountants"])
            if st.form_submit_button("Publish Notice", type="primary") and title.strip() and msg.strip():
                supabase.table("school_notices").insert({
                    "title": title.strip(), "message": msg.strip(), "audience": aud, "posted_by": user["username"]
                }).execute()
                st.rerun()
    for n in safe_fetch("school_notices", "created_at", True, 20):
        st.markdown(f'<div class="erp-card"><b>{n["title"]}</b> <span class="role-pill">{n["audience"].upper()}</span><p style="margin:6px 0;">{n["message"]}</p><small>By @{n["posted_by"]} • {n["created_at"]}</small></div><br>', unsafe_allow_html=True)

elif page == "Leave Requests":
    st.subheader("🗓️ Leave Requests & Approvals")
    if role in ("teacher", "student"):
        with st.form("req_leave", clear_on_submit=True):
            reason = st.text_area("Reason for Leave")
            if st.form_submit_button("Submit Request", type="primary") and reason.strip():
                supabase.table("leave_requests").insert({
                    "requester_username": user["username"], "requester_role": role,
                    "class_name": assigned_class, "reason": reason.strip(), "status": "pending",
                }).execute()
                st.rerun()
    leaves = safe_fetch("leave_requests", "created_at", True, 50)
    if role in ("teacher", "student"):
        leaves = [l for l in leaves if l.get("requester_username") == user["username"]]
    if leaves:
        st.dataframe(pd.DataFrame(leaves), use_container_width=True)
        if role in ("admin", "principal"):
            pending = [l for l in leaves if l.get("status") == "pending"]
            if pending:
                sel_id = st.selectbox("Pending Request ID", [l["id"] for l in pending])
                c1, c2 = st.columns(2)
                if c1.button("Approve", type="primary"):
                    supabase.table("leave_requests").update({"status": "approved", "reviewed_by": user["username"]}).eq("id", sel_id).execute()
                    st.rerun()
                if c2.button("Reject"):
                    supabase.table("leave_requests").update({"status": "rejected", "reviewed_by": user["username"]}).eq("id", sel_id).execute()
                    st.rerun()

elif page == "User Provisioning":
    if role == "admin":
        allowed = ["principal", "accountant"]
    elif role == "principal":
        allowed = ["teacher", "accountant"]
    elif role == "teacher":
        allowed = ["student"]
    else:
        st.error("Access denied."); st.stop()

    with st.form("create_user_form", clear_on_submit=True):
        c1, c2, c3 = st.columns(3)
        full_name = c1.text_input("Full Name")
        username = c2.text_input("Login Username").strip().lower()
        raw_pw = c3.text_input("Password", type="password")
        target_role = st.selectbox("Role to Create", allowed)
        cls_val = assigned_class if (target_role == "student" and role == "teacher") else st.text_input("Assigned Class", value=assigned_class or "Class 8")
        if st.form_submit_button("Create Account", type="primary"):
            if not full_name.strip() or not username or len(raw_pw) < 6:
                st.error("Valid name, username, and 6+ char password required.")
            else:
                supabase.table("erp_users").insert({
                    "username": username, "full_name": full_name.strip(), "role": target_role,
                    "assigned_class": cls_val.strip() if target_role in ("teacher", "student") and cls_val else None,
                    "password_hash": hash_password(raw_pw), "created_by": f"{role}:{user['username']}", "is_active": True,
                }).execute()
                sync_admin_vault(username, target_role, raw_pw, user["username"])
                st.success(f"Created @{username} ({target_role})!"); st.rerun()

    users = safe_fetch("erp_users", "created_at", True)
    if role == "teacher":
        users = [u for u in users if u.get("role") == "student" and u.get("assigned_class") == assigned_class]
    elif role == "principal":
        users = [u for u in users if u.get("role") in ("teacher", "student", "accountant")]
    if users:
        st.dataframe(pd.DataFrame(users)[["username", "full_name", "role", "assigned_class", "created_by", "is_active"]], use_container_width=True)

    # --- SPRL Remove User inside User Provisioning ---
    st.divider()
    st.subheader("Remove / Deactivate Account")
    _rows = [r for r in (safe_fetch("erp_users", "created_at", True) or []) if str(r.get("role", "")).lower() in ("teacher", "student", "accountant")]
    if role == "teacher":
        _rows = [r for r in _rows if r.get("role") == "student" and r.get("assigned_class") == assigned_class]
    elif role == "principal":
        _rows = [r for r in _rows if r.get("role") in ("teacher", "student", "accountant")]
    if _rows:
        _opts = {f"{r.get('full_name') or r.get('username')} (@{r.get('username')}) - {r.get('role')} [{r.get('assigned_class') or 'N/A'} | active={r.get('is_active')}]": r.get("username") for r in _rows}
        _lbl = st.selectbox("Select Account", list(_opts.keys()), key="sprl_del_sel")
        _u = _opts[_lbl]
        _ok = st.checkbox(f"Confirm @{_u}", key="sprl_del_ok")
        _c1, _c2 = st.columns(2)
        if _c1.button("Deactivate", disabled=not _ok, key="sprl_deact"):
            supabase.table("erp_users").update({"is_active": False}).eq("username", _u).execute()
            st.success(f"@{_u} deactivated."); st.rerun()
        if _c2.button("Delete", type="primary", disabled=not _ok, key="sprl_del"):
            supabase.table("erp_users").delete().eq("username", _u).execute()
            st.success(f"@{_u} deleted."); st.rerun()
    else:
        st.info("No removable accounts.")

elif page == "Students & Fees":
    rows = [s for s in students_all if s.get("class_name") == assigned_class] if role == "teacher" and assigned_class else students_all
    if role == "teacher" and assigned_class:
        with st.form("add_student_scoped", clear_on_submit=True):
            c1, c2, c3 = st.columns(3)
            name, roll, fee = c1.text_input("Student Name"), c2.text_input("Roll No"), c3.number_input("Monthly Fee (₹)", min_value=0, value=1500, step=100)
            if st.form_submit_button("Add Student", type="primary") and name.strip() and roll.strip():
                supabase.table("students").insert({"full_name": name.strip(), "class_name": assigned_class, "roll_no": roll.strip(), "monthly_fee": fee}).execute()
                st.rerun()
    if rows:
        st.dataframe(pd.DataFrame(rows), use_container_width=True)

elif page == "Payroll & Expenses":
    if role not in ("admin", "principal"):
        st.error("Access denied."); st.stop()
    with st.form("add_exp", clear_on_submit=True):
        c1, c2 = st.columns([3, 1])
        title, amt = c1.text_input("Payroll / Expense Note"), c2.number_input("Amount (₹)", min_value=0, value=5000, step=100)
        if st.form_submit_button("Save", type="primary") and title.strip():
            supabase.table("expenses").insert({"title": title.strip(), "category": "Payroll/Operations", "amount": amt}).execute()
            st.rerun()
    ex = safe_fetch("expenses", "created_at", True)
    if ex:
        st.dataframe(pd.DataFrame(ex), use_container_width=True)

elif page == "Live Camera Attendance":
    if not settings:
        st.error("Save School Location Settings first."); st.stop()
    loc = get_geolocation()
    user_lat = user_lng = dist = None
    in_radius = False
    if loc and "coords" in loc:
        user_lat, user_lng = loc["coords"]["latitude"], loc["coords"]["longitude"]
        dist = round(haversine_m(user_lat, user_lng, settings["latitude"], settings["longitude"]))
        in_radius = dist <= settings["radius_meters"]
        (st.success if in_radius else st.error)(f"{'Inside' if in_radius else 'Outside'} campus ({dist}m / {settings['radius_meters']}m)")
    photo = st.camera_input("Take Live Photo (Camera Only)")
    if photo is not None and user_lat is not None and st.button("Submit Attendance", type="primary"):
        path = f"teacher-{int(time.time())}.jpg"
        supabase.storage.from_("attendance-photos").upload(path, photo.getvalue(), {"content-type": "image/jpeg"})
        pub_url = supabase.storage.from_("attendance-photos").get_public_url(path)
        supabase.table("teacher_attendance").insert({"status": "present" if in_radius else "flagged", "latitude": user_lat, "longitude": user_lng, "distance_meters": dist, "live_photo_url": pub_url}).execute()
        st.success("Attendance saved!"); st.rerun()

elif page == "School Location Settings":
    if role not in ("admin", "principal"):
        st.error("Access denied."); st.stop()
    with st.form("loc_form"):
        s_name = st.text_input("School Name", value=settings["school_name"] if settings else "")
        c1, c2, c3 = st.columns(3)
        lat = c1.number_input("Latitude", value=float(settings["latitude"]) if settings else 27.85, format="%.6f")
        lng = c2.number_input("Longitude", value=float(settings["longitude"]) if settings else 79.75, format="%.6f")
        rad = c3.number_input("Radius (m)", min_value=20, max_value=2000, value=int(settings["radius_meters"]) if settings else 200, step=10)
        if st.form_submit_button("Save School Location", type="primary") and s_name.strip():
            supabase.table("school_settings").upsert({"id": 1, "school_name": s_name.strip(), "latitude": lat, "longitude": lng, "radius_meters": int(rad)}).execute()
            st.success("Saved!"); st.rerun()

elif page == "AI Campus Bot":
    st.subheader("?? SPRL Campus Bot (Standalone ? No External AI Model)")
    st.caption("100% self-contained rule + DB assistant. Kisi Gemini/OpenAI/third-party model par depend nahi karta.")
    if "bot_history" not in st.session_state:
        st.session_state.bot_history = []

    q_cols = st.columns(4)
    presets = ["Fee defaulters", "Timetable", "Homework", "Exam dates"]
    picked = None
    for i, label in enumerate(presets):
        if q_cols[i].button(label, use_container_width=True):
            picked = label

    prompt_val = st.text_input("Apna sawal likhein", value=picked or "", placeholder="e.g. fee defaulters, timetable, attendance, notices")
    if st.button("Ask Bot", type="primary") and prompt_val.strip():
        reply = sprl_local_ai_bot(prompt_val, role, user["username"], user["full_name"], assigned_class)
        st.session_state.bot_history.append((prompt_val.strip(), reply))
        log_audit(user["username"], role, "AI_BOT_QUERY", prompt_val.strip()[:120])

    for q_txt, a_txt in reversed(st.session_state.bot_history[-15:]):
        st.markdown(f'<div class="erp-card"><b>You:</b> {q_txt}<br><br><b>SPRL Bot:</b><pre style="white-space:pre-wrap;margin:6px 0 0 0;font-family:inherit;">{a_txt}</pre></div><br>', unsafe_allow_html=True)

elif page == "Timetable":
    st.subheader("???? Weekly Class Timetable ? Surendra Prakash Ramratan Lal Convent School")
    if role in ("admin", "principal", "teacher"):
        with st.form("add_tt", clear_on_submit=True):
            c1, c2, c3, c4, c5 = st.columns(5)
            cls_n = c1.text_input("Class", value=assigned_class or "Class 8", disabled=(role == "teacher"))
            day_n = c2.selectbox("Day", ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday"])
            per_n = c3.number_input("Period", min_value=1, max_value=10, value=1)
            sub_n = c4.text_input("Subject")
            tch_n = c5.text_input("Teacher", value=user["full_name"])
            if st.form_submit_button("Save Period", type="primary") and sub_n.strip():
                supabase.table("school_timetable").insert({
                    "class_name": (assigned_class if role == "teacher" else cls_n).strip(),
                    "day_name": day_n, "period_no": int(per_n),
                    "subject": sub_n.strip(), "teacher_name": tch_n.strip(),
                    "created_by": user["username"],
                }).execute()
                log_audit(user["username"], role, "TIMETABLE_ADD", f"{cls_n} {day_n} P{per_n} {sub_n}")
                st.rerun()
    rows = safe_fetch("school_timetable", "created_at", True)
    if role in ("teacher", "student") and assigned_class:
        rows = [r for r in rows if r.get("class_name") == assigned_class]
    st.dataframe(pd.DataFrame(rows) if rows else pd.DataFrame(), use_container_width=True)

elif page == "Homework & Study Material":
    st.subheader("?? Homework & Study Material")
    if role in ("admin", "principal", "teacher"):
        with st.form("add_hw", clear_on_submit=True):
            c1, c2, c3 = st.columns(3)
            cls_n = c1.text_input("Class", value=assigned_class or "Class 8", disabled=(role == "teacher"))
            sub_n = c2.text_input("Subject")
            due_d = c3.text_input("Due Date", datetime.now().strftime("%d-%m-%Y"))
            title_n = st.text_input("Homework / Topic Title")
            url_n = st.text_input("Drive / PDF / Notes Link")
            if st.form_submit_button("Publish Material", type="primary") and title_n.strip():
                supabase.table("homework_materials").insert({
                    "class_name": (assigned_class if role == "teacher" else cls_n).strip(),
                    "subject": sub_n.strip() or "General", "title": title_n.strip(),
                    "resource_url": url_n.strip() or "In-Class Notes", "due_date": due_d.strip(),
                    "posted_by": user["username"],
                }).execute()
                log_audit(user["username"], role, "HOMEWORK_ADD", title_n)
                st.rerun()
    rows = safe_fetch("homework_materials", "created_at", True)
    if role in ("teacher", "student") and assigned_class:
        rows = [r for r in rows if r.get("class_name") == assigned_class]
    st.dataframe(pd.DataFrame(rows) if rows else pd.DataFrame(), use_container_width=True)

elif page == "Exams & Admit Cards":
    st.subheader("?? Exam Date-Sheet, Report Card & Admit Card")
    if role in ("admin", "principal"):
        with st.form("add_ex_sch", clear_on_submit=True):
            c1, c2, c3, c4 = st.columns(4)
            cls_n = c1.text_input("Class", "Class 8")
            ex_n = c2.text_input("Exam", "Annual Exam")
            sub_n = c3.text_input("Subject", "Science")
            ex_d = c4.date_input("Date")
            if st.form_submit_button("Add Exam Slot", type="primary") and sub_n.strip():
                supabase.table("exam_schedule").insert({
                    "class_name": cls_n.strip(), "exam_name": ex_n.strip(),
                    "subject": sub_n.strip(), "exam_date": str(ex_d),
                    "timing": "09:00 AM - 12:00 PM", "created_by": user["username"],
                }).execute()
                st.rerun()
    sched = safe_fetch("exam_schedule", "exam_date", False)
    if role in ("teacher", "student") and assigned_class:
        sched = [s for s in sched if s.get("class_name") == assigned_class]
    st.dataframe(pd.DataFrame(sched) if sched else pd.DataFrame(), use_container_width=True)
    if students_all:
        names = [s["full_name"] for s in students_all]
        sel_n = st.selectbox("Generate Admit Card / TC Draft", names)
        doc_type = st.radio("Document Type", ["Admit Card", "Transfer Certificate (TC) Draft"], horizontal=True)
        doc_txt = (
            f"SURENDRA PRAKASH RAMRATAN LAL CONVENT SCHOOL (SPRL Convent School)\n"
            f"Document: {doc_type}\nCandidate: {sel_n}\nIssued By: {user['full_name']} ({role.upper()})\nDate: {datetime.now():%d-%m-%Y}\n"
        )
        st.download_button(f"Download {doc_type} (.txt)", doc_txt, file_name=f"{sel_n.replace(' ', '_')}_doc.txt")

elif page == "Fee Due Tracker":
    st.subheader("?? Fee Due / Defaulter Tracker")
    paid_names = {f.get("student_name", "").strip().lower() for f in fees_all}
    due_rows = []
    for s in students_all:
        is_paid = s.get("full_name", "").strip().lower() in paid_names
        due_rows.append({
            "student_name": s.get("full_name"),
            "class_name": s.get("class_name"),
            "roll_no": s.get("roll_no"),
            "monthly_fee": s.get("monthly_fee"),
            "status": "PAID" if is_paid else "PENDING / DUE",
        })
    if due_rows:
        df_due = pd.DataFrame(due_rows)
        st.dataframe(df_due, use_container_width=True)
        st.download_button("Export Fee Due Report (CSV)", df_due.to_csv(index=False), "sprl_fee_due.csv", "text/csv")
    else:
        st.info("No students found.")

elif page == "Audit Logs":
    if role != "admin":
        st.error("Admin only."); st.stop()
    st.subheader("???? Admin Audit Trail")
    logs = safe_fetch("audit_logs", "created_at", True, 200)
    st.dataframe(pd.DataFrame(logs) if logs else pd.DataFrame(), use_container_width=True)


elif page == "Campus Photos & Branding":
    if not can_manage_media(role, user["username"]):
        st.error("Sirf Admin, Principal, ya unke appointed user hi photos change kar sakte hain.")
        st.stop()
    st.subheader("??? School & Students Photo Branding")
    cur_school, cur_students, cur_editors = get_school_media()
    with st.form("branding_media_form"):
        new_school = st.text_input("Login Page School Photo URL", value=cur_school, placeholder="https://.../school-building.jpg")
        new_students = st.text_input("Portal Inside Students Photo URL", value=cur_students, placeholder="https://.../students.jpg")
        new_editors = st.text_input(
            "Appointed Users (comma-separated usernames who can edit photos)",
            value=cur_editors,
            disabled=(role not in ("admin", "principal")),
            placeholder="e.g. clerk1, teacher_rahul"
        )
        if st.form_submit_button("Save Photos & Permissions", type="primary"):
            rows = safe_fetch("school_settings", "id", False, 1)
            payload = {
                "school_photo_url": new_school.strip(),
                "students_photo_url": new_students.strip(),
                "media_editors": (new_editors if role in ("admin", "principal") else cur_editors).strip(),
            }
            if rows:
                supabase.table("school_settings").update(payload).eq("id", rows[0]["id"]).execute()
            else:
                payload["school_name"] = "SPRL Convent School"
                supabase.table("school_settings").insert(payload).execute()
            log_audit(user["username"], role, "BRANDING_UPDATE", "Updated school/students photos")
            st.success("Photos & permissions saved!")
            st.rerun()
    c1, c2 = st.columns(2)
    with c1:
        st.caption("Login Page ? School Photo Preview")
        if cur_school:
            st.image(cur_school, use_container_width=True)
        else:
            st.info("No school photo URL set yet.")
    with c2:
        st.caption("Inside Portal ? Students Photo Preview")
        if cur_students:
            st.image(cur_students, use_container_width=True)
        else:
            st.info("No students photo URL set yet.")

elif page == "Admission Form":
    st.subheader("?? Student Admission Form ? SPRL Convent School")
    if role in ("admin", "principal", "accountant"):
        with st.form("admission_form_create", clear_on_submit=True):
            c1, c2, c3 = st.columns(3)
            s_name = c1.text_input("Student Full Name")
            p_name = c2.text_input("Father / Mother Name")
            cls_name = c3.text_input("Class for Admission", "Class 1")
            c4, c5, c6 = st.columns(3)
            dob_val = c4.text_input("Date of Birth (DD-MM-YYYY)")
            phone_val = c5.text_input("Parent Mobile Number")
            fee_val = c6.number_input("Monthly Fee (INR)", min_value=0.0, value=1000.0)
            adm_photo_url = st.text_input("Student Photo URL (Admission Time)", placeholder="https://.../student.jpg")
            addr_val = st.text_area("Address")
            if st.form_submit_button("Submit Admission Form", type="primary") and s_name.strip() and cls_name.strip():
                supabase.table("admission_forms").insert({
                    "student_name": s_name.strip(),
                    "parent_name": p_name.strip(),
                    "class_name": cls_name.strip(),
                    "dob": dob_val.strip(),
                    "phone": phone_val.strip(),
                    "address": addr_val.strip(),
                    "photo_url": adm_photo_url.strip(),
                    "monthly_fee": float(fee_val),
                    "submitted_by": f"{role}:{user['username']}",
                    "status": "submitted",
                }).execute()
                log_audit(user["username"], role, "ADMISSION_CREATE", f"{s_name.strip()} -> {cls_name.strip()}")
                st.success(f"Admission saved for {s_name.strip()} ({cls_name.strip()})!")
                st.rerun()
    elif role != "teacher":
        st.warning("Admission form sirf Fees Clerk, Principal, Admin, aur respective Class Teacher ke liye hai.")

    adm_rows = safe_fetch("admission_forms", "created_at", True, 200)
    if role == "teacher" and assigned_class:
        adm_rows = [r for r in adm_rows if (r.get("class_name") or "").strip().lower() == assigned_class.strip().lower()]
        st.info(f"Aap apni class ({assigned_class}) ke naye admissions dekh rahe hain.")
    st.dataframe(pd.DataFrame(adm_rows) if adm_rows else pd.DataFrame(), use_container_width=True)

elif page == "Test Section":
    st.subheader("?? Class Test & Quiz Section")
    if role in ("admin", "principal", "teacher"):
        with st.form("create_test_form", clear_on_submit=True):
            c1, c2, c3 = st.columns(3)
            t_cls = c1.text_input("Class", value=assigned_class or "Class 8", disabled=(role == "teacher"))
            t_sub = c2.text_input("Subject", "Science")
            t_title = c3.text_input("Test Title", "Unit Test 1")
            t_q = st.text_area("Question")
            oa, ob, oc, od = st.columns(4)
            opt_a = oa.text_input("Option A")
            opt_b = ob.text_input("Option B")
            opt_c = oc.text_input("Option C")
            opt_d = od.text_input("Option D")
            corr = st.selectbox("Correct Option", ["A", "B", "C", "D"])
            if st.form_submit_button("Publish Test Question", type="primary") and t_q.strip():
                supabase.table("class_tests").insert({
                    "class_name": (assigned_class if role == "teacher" else t_cls).strip(),
                    "subject": t_sub.strip(),
                    "title": t_title.strip(),
                    "question": t_q.strip(),
                    "option_a": opt_a.strip(),
                    "option_b": opt_b.strip(),
                    "option_c": opt_c.strip(),
                    "option_d": opt_d.strip(),
                    "correct_option": corr,
                    "created_by": user["username"],
                }).execute()
                log_audit(user["username"], role, "TEST_ADD", f"{t_title} ({t_cls})")
                st.success("Test question published!")
                st.rerun()

    tests = safe_fetch("class_tests", "created_at", True, 100)
    if role in ("teacher", "student") and assigned_class:
        tests = [t for t in tests if (t.get("class_name") or "").strip().lower() == assigned_class.strip().lower()]

    if role == "student":
        if not tests:
            st.info("Aapki class ke liye abhi koi active test nahi hai.")
        for t in tests:
            with st.form(f"ans_test_{t['id']}"):
                st.markdown(f"**[{t.get('subject')}] {t.get('title')}** ? {t.get('question')}")
                choice = st.radio(
                    "Select Answer",
                    [f"A: {t.get('option_a')}", f"B: {t.get('option_b')}", f"C: {t.get('option_c')}", f"D: {t.get('option_d')}"],
                    key=f"rad_{t['id']}"
                )
                if st.form_submit_button("Submit Answer"):
                    sel_letter = choice.split(":")[0].strip()
                    is_ok = (sel_letter == t.get("correct_option"))
                    supabase.table("test_submissions").insert({
                        "test_id": t["id"],
                        "class_name": t.get("class_name"),
                        "student_username": user["username"],
                        "student_name": user["full_name"],
                        "selected_option": sel_letter,
                        "is_correct": is_ok,
                    }).execute()
                    if is_ok:
                        st.success("Correct Answer!")
                    else:
                        st.warning(f"Saved! Correct option was {t.get('correct_option')}.")
    else:
        st.caption("Published Test Questions")
        st.dataframe(pd.DataFrame(tests) if tests else pd.DataFrame(), use_container_width=True)
        subs = safe_fetch("test_submissions", "submitted_at", True, 200)
        if role == "teacher" and assigned_class:
            subs = [s for s in subs if (s.get("class_name") or "").strip().lower() == assigned_class.strip().lower()]
        st.caption("Student Test Submissions")
        st.dataframe(pd.DataFrame(subs) if subs else pd.DataFrame(), use_container_width=True)


elif page == "Fee Concessions":
    st.subheader("??? Fee Concessions & Scholarships")
    if role in ("admin", "principal", "accountant"):
        with st.form("add_conc", clear_on_submit=True):
            c1, c2, c3 = st.columns(3)
            s_n = c1.text_input("Student Name")
            c_n = c2.text_input("Class", "Class 8")
            amt = c3.number_input("Discount Amount (INR)", min_value=0.0, value=500.0)
            rsn = st.text_input("Reason (e.g. Merit, Sibling, EWS)")
            if st.form_submit_button("Save Concession", type="primary") and s_n.strip() and rsn.strip():
                supabase.table("fee_concessions").insert({
                    "student_name": s_n.strip(),
                    "class_name": c_n.strip(),
                    "discount_amount": float(amt),
                    "reason": rsn.strip(),
                    "approved_by": f"{role}:{user['username']}",
                }).execute()
                log_audit(user["username"], role, "CONCESSION_ADD", f"{s_n} - Rs.{amt}")
                st.rerun()
    rows = safe_fetch("fee_concessions", "created_at", True, 200)
    if role == "student":
        rows = [r for r in rows if (r.get("student_name") or "").strip().lower() == user["full_name"].strip().lower()]
    st.dataframe(pd.DataFrame(rows) if rows else pd.DataFrame(), use_container_width=True)

elif page == "Certificate & Doc Desk":
    st.subheader("?? Bonafide / TC / Document Requests")
    with st.form("req_doc", clear_on_submit=True):
        c1, c2, c3 = st.columns(3)
        s_n = c1.text_input("Student Name", value=user["full_name"] if role == "student" else "")
        c_n = c2.text_input("Class", value=assigned_class or "Class 8")
        d_t = c3.selectbox("Document Type", ["Bonafide Certificate", "Transfer Certificate (TC)", "Character Certificate", "Fee Structure"])
        rmk = st.text_input("Remarks")
        if st.form_submit_button("Submit Request", type="primary") and s_n.strip():
            supabase.table("doc_requests").insert({
                "student_name": s_n.strip(),
                "class_name": c_n.strip(),
                "doc_type": d_t,
                "remarks": rmk.strip(),
                "status": "pending",
                "requested_by": user["username"],
            }).execute()
            log_audit(user["username"], role, "DOC_REQ", f"{s_n} - {d_t}")
            st.rerun()
    rows = safe_fetch("doc_requests", "created_at", True, 200)
    if role == "teacher" and assigned_class:
        rows = [r for r in rows if (r.get("class_name") or "").strip().lower() == assigned_class.strip().lower()]
    if role == "student":
        rows = [r for r in rows if r.get("requested_by") == user["username"]]
    st.dataframe(pd.DataFrame(rows) if rows else pd.DataFrame(), use_container_width=True)
    if role in ("admin", "principal") and rows:
        req_ids = [r["id"] for r in rows]
        sel_id = st.selectbox("Update Request Status (ID)", req_ids)
        new_st = st.selectbox("Status", ["approved", "rejected", "issued"])
        if st.button("Update Doc Status"):
            supabase.table("doc_requests").update({"status": new_st}).eq("id", sel_id).execute()
            log_audit(user["username"], role, "DOC_STATUS", f"#{sel_id} -> {new_st}")
            st.rerun()

elif page == "PTM & Alerts":
    st.subheader("?? PTM Planner & Parent Alert Templates")
    if role in ("admin", "principal", "teacher"):
        with st.form("add_ptm", clear_on_submit=True):
            c1, c2, c3 = st.columns(3)
            ttl = c1.text_input("Event / PTM Title", "Monthly PTM")
            c_sc = c2.text_input("Class Scope", value=assigned_class or "All Classes")
            ev_d = c3.date_input("Date")
            slot = st.text_input("Time Slots", "09:30 AM - 01:00 PM")
            if st.form_submit_button("Publish Event", type="primary") and ttl.strip():
                supabase.table("ptm_events").insert({
                    "title": ttl.strip(),
                    "class_scope": c_sc.strip(),
                    "event_date": str(ev_d),
                    "slot_info": slot.strip(),
                    "created_by": user["username"],
                }).execute()
                log_audit(user["username"], role, "PTM_ADD", ttl)
                st.rerun()
    ev_rows = safe_fetch("ptm_events", "event_date", False, 100)
    st.dataframe(pd.DataFrame(ev_rows) if ev_rows else pd.DataFrame(), use_container_width=True)

    st.divider()
    st.caption("Copy-Ready Parent WhatsApp / SMS Alert Drafts")
    alert_type = st.selectbox("Alert Type", ["Absent Alert", "Fee Due Reminder", "PTM Invitation"])
    stu_input = st.text_input("Student Name", "Student")
    cls_input = st.text_input("Class", assigned_class or "Class 8")
    if alert_type == "Absent Alert":
        msg = f"SPRL Convent School: {stu_input} ({cls_input}) aaj absent hai. Kripya reason update karein."
    elif alert_type == "Fee Due Reminder":
        msg = f"SPRL Convent School: {stu_input} ({cls_input}) ki school fee pending hai. Kripya fees desk par sampark karein."
    else:
        msg = f"SPRL Convent School: {cls_input} ke parents ko PTM ke liye amantrit kiya jata hai."
    st.code(msg, language="text")


elif page == "My Profile Photo":
    st.subheader("My Profile Photo")
    cur_p = get_user_photo_url(user)
    if cur_p:
        st.image(cur_p, caption=user.get("full_name", user["username"]), width=180)
    with st.form("self_photo_form"):
        new_p = st.text_input("New Profile Photo URL", value=cur_p, placeholder="https://.../my-photo.jpg")
        if st.form_submit_button("Update My Photo", type="primary"):
            supabase.table("erp_users").update({"photo_url": new_p.strip()}).eq("username", user["username"]).execute()
            st.session_state.user["photo_url"] = new_p.strip()
            log_audit(user["username"], role, "PHOTO_UPDATE", "User updated profile photo")
            st.success("Profile photo updated!")
            st.rerun()

elif page == "WhatsApp & Fee Alerts":
    st.subheader("WhatsApp & Fee Alerts")
    import urllib.parse
    adm_all = safe_fetch("admission_forms", "created_at", True, 300)
    phone_map = {
        (a.get("student_name") or "").strip().lower(): (a.get("phone") or "").strip()
        for a in adm_all if (a.get("phone") or "").strip()
    }
    paid_names = {(f.get("student_name") or "").strip().lower() for f in fees_all}

    tab1, tab2, tab3 = st.tabs(["Pending Fee Alerts", "Custom WhatsApp Alert", "Parent Directory"])
    with tab1:
        pending_list = [s for s in students_all if (s.get("full_name") or "").strip().lower() not in paid_names]
        if not pending_list:
            st.success("Sabhi visible students ki fee PAID hai.")
        for s in pending_list[:50]:
            sn = s.get("full_name") or "Student"
            cn = s.get("class_name") or ""
            fee_amt = s.get("monthly_fee") or 0
            ph = (s.get("parent_phone") or phone_map.get(sn.lower(), "")).replace(" ", "").replace("+", "")
            wa_text = f"SPRL Convent School: Dear Parent, {sn} ({cn}) ki monthly fee Rs.{fee_amt} pending hai. Kripya fees desk par jama karein."
            c1, c2 = st.columns([3, 1])
            c1.write(f"**{sn}** ({cn}) - Due: Rs.{fee_amt} | Phone: {ph or 'Not set'}")
            if ph:
                wa_num = ph if ph.startswith("91") else f"91{ph}"
                wa_url = f"https://wa.me/{wa_num}?text={urllib.parse.quote(wa_text)}"
                c2.link_button("Send WhatsApp", wa_url, use_container_width=True)
            else:
                c2.caption("No phone")

    with tab2:
        alert_kind = st.selectbox("Alert Type", ["Fee Due Reminder", "Absent Alert", "PTM Invitation", "Exam Schedule"])
        c_stu = st.text_input("Student Name", "Student")
        c_cls = st.text_input("Class", assigned_class or "Class 8")
        c_ph = st.text_input("Parent Mobile (10 digits)", placeholder="9876543210")
        msgs = {
            "Fee Due Reminder": f"SPRL Convent School: {c_stu} ({c_cls}) ki school fee pending hai. Kripya samay par jama karein.",
            "Absent Alert": f"SPRL Convent School: {c_stu} ({c_cls}) aaj school mein absent hai. Kripya reason batayein.",
            "PTM Invitation": f"SPRL Convent School: {c_cls} ke parents ko monthly PTM ke liye amantrit kiya jata hai.",
            "Exam Schedule": f"SPRL Convent School: {c_cls} ki exam date-sheet ERP portal par publish ho gayi hai.",
        }
        msg_body = st.text_area("Message", value=msgs[alert_kind])
        clean_ph = c_ph.strip().replace(" ", "").replace("+", "")
        if clean_ph:
            wa_num = clean_ph if clean_ph.startswith("91") else f"91{clean_ph}"
            st.link_button("Open in WhatsApp", f"https://wa.me/{wa_num}?text={urllib.parse.quote(msg_body)}", type="primary")
        else:
            st.code(msg_body, language="text")

    with tab3:
        st.dataframe(pd.DataFrame(adm_all)[["student_name", "parent_name", "class_name", "phone"]] if adm_all else pd.DataFrame(), use_container_width=True)

elif page == "Receipts & Report Cards":
    st.subheader("Printable Fee Receipts & Report Cards")
    if fees_all:
        fee_opts = [f"{f.get('student_name')} | Rs.{f.get('amount_paid')} | {str(f.get('paid_at',''))[:10]}" for f in fees_all]
        sel_fee_idx = st.selectbox("Select Fee Receipt", range(len(fee_opts)), format_func=lambda i: fee_opts[i])
        f_row = fees_all[sel_fee_idx]
        receipt_txt = "\n".join([
            "========================================",
            "  SPRL CONVENT SCHOOL",
            "  Surendra Prakash Ramratan Lal Convent School",
            "========================================",
            "Student   : " + str(f_row.get("student_name", "")),
            "Class     : " + str(f_row.get("class_name", "N/A")),
            "Amount    : Rs." + str(f_row.get("amount_paid", "")),
            "Mode      : " + str(f_row.get("payment_mode", "Cash/UPI")),
            "Date      : " + str(f_row.get("paid_at", ""))[:10],
            "----------------------------------------",
            "Authorized Signature: __________________",
        ])
        st.code(receipt_txt, language="text")
        st.download_button("Download Fee Receipt (.txt)", receipt_txt, file_name="sprl_fee_receipt.txt")
    else:
        st.info("No fee payments recorded yet.")

elif page == "CCTV":
    if role not in ("admin", "principal"):
        st.error("Access denied."); st.stop()
    cols = st.columns(2)
    for i, cam in enumerate(["Main Gate CAM-01", "Corridor CAM-02", "Office CAM-03", "Playground CAM-04"]):
        cols[i % 2].info(f"📹 **{cam}** — ● RTSP Ready")

# --- SPRL FULL ADMISSION FORM START ---

from supabase import create_client

@st.cache_resource
def _get_erp_photos_admin_client():
    url = st.secrets.get("SUPABASE_URL")
    key = st.secrets.get("SUPABASE_SERVICE_ROLE_KEY")
    if not url or not key:
        return None
    return create_client(url, key)

def upload_erp_photo(supabase, file_path: str, data: bytes, content_type: str = "image/jpeg") -> str:
    opts = {"content-type": content_type}
    try:
        supabase.storage.from_("erp-photos").upload(file_path, data, opts)
        client = supabase
    except Exception:
        admin_client = _get_erp_photos_admin_client()
        if admin_client is None:
            raise
        admin_client.storage.from_("erp-photos").upload(file_path, data, opts)
        client = admin_client
    public_url = client.storage.from_("erp-photos").get_public_url(file_path)
    if isinstance(public_url, dict):
        return public_url.get("publicUrl") or public_url.get("public_url") or ""
    return str(public_url)

def render_sprl_admission_form(supabase):
    st.subheader("New Student Admission Form")
    photo_file = st.file_uploader("Upload Student Photo (JPG/PNG/WEBP)", type=["jpg", "jpeg", "png", "webp"], key="sprl_adm_photo")
    with st.form("full_admission_form", clear_on_submit=True):
        st.markdown("#### 1. Student Details")
        c1, c2, c3 = st.columns(3)
        student_name = c1.text_input("Student Full Name *")
        class_name = c2.selectbox("Class *", ["Nursery", "LKG", "UKG", "Class 1", "Class 2", "Class 3", "Class 4", "Class 5", "Class 6", "Class 7", "Class 8", "Class 9", "Class 10", "Class 11", "Class 12"])
        dob = c3.date_input("Date of Birth *")
        c4, c5, c6 = st.columns(3)
        gender = c4.selectbox("Gender", ["Male", "Female", "Other"])
        blood_group = c5.selectbox("Blood Group", ["Unknown", "A+", "A-", "B+", "B-", "O+", "O-", "AB+", "AB-"])
        category = c6.selectbox("Category", ["General", "OBC", "SC", "ST", "EWS"])
        above_class_5 = class_name in ["Class 6", "Class 7", "Class 8", "Class 9", "Class 10", "Class 11", "Class 12"]
        c7, c8 = st.columns(2)
        student_aadhaar = c7.text_input("Student Aadhaar Number (12 digits)", max_chars=12)
        apaar_label = "APAAR ID (Required above Class 5) *" if above_class_5 else "APAAR ID (Optional for Class 5 and below)"
        apaar_id = c8.text_input(apaar_label, max_chars=12)
        st.markdown("#### 2. Parents / Guardian Information")
        p1, p2, p3 = st.columns(3)
        father_name = p1.text_input("Father Name *")
        father_phone = p2.text_input("Father Phone *")
        father_occupation = p3.text_input("Father Occupation")
        m1, m2, m3 = st.columns(3)
        mother_name = m1.text_input("Mother Name *")
        mother_phone = m2.text_input("Mother Phone")
        mother_occupation = m3.text_input("Mother Occupation")
        st.markdown("#### 3. Address and Previous School Details")
        address = st.text_area("Full Residential Address *")
        a1, a2, a3 = st.columns(3)
        emergency_contact = a1.text_input("Emergency Contact Number")
        previous_school = a2.text_input("Previous School Name")
        tc_number = a3.text_input("TC Number")
        if st.form_submit_button("Submit Admission Form", type="primary"):
            if not student_name.strip() or not father_name.strip() or not father_phone.strip() or not mother_name.strip() or not address.strip():
                st.error("Please fill all required (*) fields.")
            elif above_class_5 and not apaar_id.strip():
                st.error(f"APAAR ID is required for {class_name}.")
            else:
                photo_url = None
                if photo_file is not None:
                    ext = photo_file.name.split(".")[-1].lower()
                    safe_name = re.sub(r"[^a-z0-9_]+", "_", student_name.strip().lower())
                    file_path = f"admissions/{safe_name}_{int(time.time())}.{ext}"
                    photo_url = upload_erp_photo(supabase, file_path, photo_file.getvalue(), photo_file.type or "image/jpeg")
                supabase.table("admission_forms").insert({
                    "student_name": student_name.strip(),
                    "class_name": class_name,
                    "dob": str(dob),
                    "gender": gender,
                    "blood_group": blood_group,
                    "category": category,
                    "student_aadhaar": student_aadhaar.strip() or None,
                    "apaar_id": apaar_id.strip() or None,
                    "father_name": father_name.strip(),
                    "father_phone": father_phone.strip(),
                    "parent_phone": father_phone.strip(),
                    "father_occupation": father_occupation.strip() or None,
                    "mother_name": mother_name.strip(),
                    "mother_phone": mother_phone.strip() or None,
                    "mother_occupation": mother_occupation.strip() or None,
                    "address": address.strip(),
                    "emergency_contact": emergency_contact.strip() or father_phone.strip(),
                    "previous_school": previous_school.strip() or None,
                    "tc_number": tc_number.strip() or None,
                    "photo_url": photo_url,
                }).execute()
                st.success(f"Admission saved for {student_name} ({class_name})!")
                st.rerun()
# --- SPRL FULL ADMISSION FORM END ---

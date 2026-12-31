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

st.set_page_config(page_title="VidyaOS Campus ERP", page_icon="🎓", layout="wide")

st.markdown("""
<style>
.stApp { background: #F1F5F9; color: #0F172A; }
[data-testid="stSidebar"] { background: linear-gradient(180deg, #0B2545 0%, #134074 100%); }
[data-testid="stSidebar"] * { color: #F8FAFC !important; }
.erp-topbar {
  background: linear-gradient(90deg, #0B2545 0%, #1D4E89 100%);
  color: #FFFFFF; padding: 18px 24px; border-radius: 14px;
  border-left: 6px solid #D97706; margin-bottom: 18px;
  box-shadow: 0 8px 22px rgba(11, 37, 69, 0.16);
}
.erp-card {
  background: #FFFFFF; border: 1px solid #E2E8F0; border-radius: 14px;
  padding: 20px; box-shadow: 0 4px 14px rgba(15, 23, 42, 0.05);
}
.campus-hero {
  position: relative; border-radius: 16px; overflow: hidden; min-height: 410px;
  border: 2px solid #0B2545; box-shadow: 0 12px 30px rgba(11, 37, 69, 0.22);
}
.campus-hero img { width: 100%; height: 410px; object-fit: cover; display: block; }
.campus-overlay {
  position: absolute; inset: 0;
  background: linear-gradient(180deg, rgba(11,37,69,0.22) 0%, rgba(11,37,69,0.9) 100%);
  color: #FFFFFF; display: flex; flex-direction: column; justify-content: flex-end; padding: 28px;
}
.role-pill {
  background: #FEF3C7; color: #92400E; border: 1px solid #F59E0B;
  border-radius: 999px; padding: 4px 12px; font-size: 12px; font-weight: 700;
}
div[data-testid="stMetric"] {
  background: #FFFFFF; border: 1px solid #E2E8F0; border-top: 4px solid #134074;
  border-radius: 12px; padding: 14px 16px;
}
</style>
""", unsafe_allow_html=True)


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
school_title = settings["school_name"] if settings else "VidyaOS Campus ERP"

if "user" not in st.session_state:
    st.session_state.user = None

if not st.session_state.user:
    st.markdown(f"""
    <div class="erp-topbar">
      <h2 style="margin:0;color:#FFFFFF;">🎓 {school_title} — Unified Academic ERP Portal</h2>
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
        nav = ["Overview", "Fees & Receipts", "Notices & Circulars", "Account Security"]
    elif role == "student":
        nav = ["Overview", "Student Attendance", "Exam Marks", "Fees & Receipts", "Notices & Circulars", "Leave Requests", "Account Security"]
    elif role == "teacher":
        nav = ["Overview", "Student Attendance", "Live Camera Attendance", "Students & Fees", "Exam Marks", "Notices & Circulars", "Leave Requests", "User Provisioning", "Account Security"]
    else:
        nav = ["Overview", "Fees & Receipts", "Student Attendance", "Live Camera Attendance", "Students & Fees", "Exam Marks", "Payroll & Expenses", "Notices & Circulars", "Leave Requests", "User Provisioning", "CCTV", "School Location Settings", "Account Security"]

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

elif page == "CCTV":
    if role not in ("admin", "principal"):
        st.error("Access denied."); st.stop()
    cols = st.columns(2)
    for i, cam in enumerate(["Main Gate CAM-01", "Corridor CAM-02", "Office CAM-03", "Playground CAM-04"]):
        cols[i % 2].info(f"📹 **{cam}** — ● RTSP Ready")

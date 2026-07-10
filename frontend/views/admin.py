"""Admin — file upload, project management, and user management."""
from __future__ import annotations
import httpx
import streamlit as st
from frontend.api_client import authenticated_get, invalidate_cache
from frontend.auth import is_admin
from frontend.config import BACKEND_URL

# ── Page styles ───────────────────────────────────────────────────
st.markdown("""
<style>
[data-testid="stAppViewContainer"] {
    background: linear-gradient(160deg, #0a1628 0%, #0d1b2a 60%, #101e2e 100%);
}
.section-card {
    background: rgba(27,43,60,0.7);
    border: 1px solid #1e3a5a44;
    border-radius: 12px;
    padding: 20px 22px;
    margin-bottom: 18px;
}
</style>
""", unsafe_allow_html=True)

st.markdown('<h1 style="color:#e0f0ff;margin-bottom:4px;">⚙️ Admin Panel</h1>',
            unsafe_allow_html=True)
st.markdown('<div style="color:#4a7a9a;font-size:0.88em;margin-bottom:20px;">'
            'Manage projects, upload files, and control user access.</div>',
            unsafe_allow_html=True)

token   = st.session_state.get("token", "")
headers = {"Authorization": f"Bearer {token}"}

# ══════════════════════════════════════════════════════════════════
# SECTION 1: Upload Project File
# ══════════════════════════════════════════════════════════════════
st.markdown("### 📁 Upload Project File")
st.caption("Drag and drop your Excel workbook, or click Browse. Accepted: .xlsx, .xls")

col_form, col_hint = st.columns([3, 1])
with col_form:
    with st.form("upload_form", clear_on_submit=True):
        uploaded = st.file_uploader("Drop Excel file here", type=["xlsx","xls"],
                                    accept_multiple_files=False,
                                    label_visibility="collapsed")
        c1, c2 = st.columns(2)
        with c1:
            proj_id   = st.text_input("Project ID *", placeholder="e.g. s2p_project",
                                       help="Unique key, no spaces.")
        with c2:
            proj_name = st.text_input("Project Name", placeholder="e.g. S2P Project")
        submitted = st.form_submit_button("🚀 Upload & Register", type="primary",
                                          use_container_width=True)

with col_hint:
    st.markdown("""
    <div style="background:#0e1e2e;border-radius:8px;padding:14px;
    margin-top:30px;font-size:0.82em;color:#7aa0cc;border:1px solid #1e3040;">
    <b>💡 Tips</b><br><br>
    • Sheet: <b>Project Plan</b> preferred<br>
    • If missing, first sheet used<br>
    • Re-upload to replace file<br>
    • Max 50 MB
    </div>""", unsafe_allow_html=True)

if submitted:
    if not uploaded:
        st.error("Please select an Excel file.")
    elif not proj_id:
        st.error("Project ID is required.")
    elif " " in proj_id:
        st.error("Project ID must not contain spaces.")
    else:
        with st.spinner(f"Uploading {uploaded.name}…"):
            try:
                resp = httpx.post(
                    f"{BACKEND_URL}/projects/upload", headers=headers,
                    files={"file": (uploaded.name, uploaded.getvalue(),
                        "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")},
                    data={"project_id": proj_id, "project_name": proj_name or proj_id},
                    timeout=60,
                )
                if resp.status_code in (200, 201):
                    invalidate_cache()
                    action = "updated" if "updated" in resp.json().get("message","") else "registered"
                    st.success(f"✅ **{uploaded.name}** {action} as **{proj_id}**!")
                    st.balloons()
                else:
                    st.error(f"Upload failed ({resp.status_code}): {resp.text}")
            except Exception as exc:
                st.error(f"Connection error: {exc}")

# ══════════════════════════════════════════════════════════════════
# SECTION 2: Registered Projects
# ══════════════════════════════════════════════════════════════════
st.divider()
st.markdown("### 📋 Registered Projects")
resp = authenticated_get("/projects/list")
if resp.status_code == 200:
    projects = resp.json()
    if projects:
        rows = [{
            "Project ID":  p.get("project_id",""),
            "Name":        p.get("project_name",""),
            "File":        p.get("file_path","").replace("\\","/").split("/")[-1],
            "Registered":  (p.get("registered_at") or "")[:10],
            "Active":      "✅" if p.get("is_active") else "❌",
        } for p in projects]
        st.dataframe(rows, use_container_width=True, hide_index=True)
        with st.expander("🗑️ Remove a project"):
            del_id = st.selectbox("Select project to remove",
                                  [p["project_id"] for p in projects], key="del_sel")
            if st.button("Remove", type="secondary"):
                dr = httpx.delete(f"{BACKEND_URL}/projects/{del_id}",
                                  headers=headers, timeout=10)
                if dr.status_code == 200:
                    invalidate_cache()
                    st.success(f"'{del_id}' removed."); st.rerun()
                else:
                    st.error(f"Could not remove: {dr.text}")
    else:
        st.info("No projects registered yet. Upload your first file above.")
else:
    st.error("Could not load project list.")

# ══════════════════════════════════════════════════════════════════
# SECTION 3: User Management (Admin only)
# ══════════════════════════════════════════════════════════════════
st.divider()
st.markdown("### 👥 User Management")

if not is_admin():
    st.info("🔒 Only admins can manage users.")
else:
    # Create new user
    with st.expander("➕ Create New User", expanded=True):
        with st.form("create_user_form", clear_on_submit=True):
            cu1, cu2, cu3 = st.columns(3)
            with cu1:
                new_username = st.text_input("Username *", placeholder="e.g. john_doe")
            with cu2:
                new_password = st.text_input("Password *", type="password",
                                              placeholder="Min 6 characters")
            with cu3:
                new_role = st.selectbox("Role", ["viewer", "admin"],
                                         help="viewer = read-only | admin = full access")
            create_submitted = st.form_submit_button("Create User", type="primary",
                                                     use_container_width=True)
        if create_submitted:
            if not new_username or not new_password:
                st.error("Username and password are required.")
            elif len(new_password) < 6:
                st.error("Password must be at least 6 characters.")
            else:
                cr = httpx.post(
                    f"{BACKEND_URL}/auth/admin/create-user",
                    headers=headers,
                    json={"username": new_username,
                          "password": new_password,
                          "role": new_role},
                    timeout=10,
                )
                if cr.status_code == 201:
                    st.success(f"✅ User **{new_username}** created with role **{new_role}**!")
                elif cr.status_code == 400:
                    st.error("Username already exists.")
                else:
                    st.error(f"Failed: {cr.text}")

    # List users
    st.markdown("#### Current Users")
    ur = httpx.get(f"{BACKEND_URL}/auth/admin/users", headers=headers, timeout=10)
    if ur.status_code == 200:
        users = ur.json()
        if users:
            user_rows = [{
                "Username": u.get("username",""),
                "Role":     u.get("role","viewer"),
                "Status":   "✅ Active" if u.get("is_active", True) else "❌ Inactive",
                "Created":  (u.get("created_at") or "")[:10],
            } for u in users]
            st.dataframe(user_rows, use_container_width=True, hide_index=True)

            # Manage user actions
            with st.expander("🔧 Manage a User"):
                other_users = [u["username"] for u in users
                               if u["username"] != st.session_state.get("username","admin")]
                if other_users:
                    sel_user = st.selectbox("Select user", other_users, key="mgmt_user")
                    sel_user_doc = next((u for u in users if u["username"]==sel_user), {})
                    is_currently_active = sel_user_doc.get("is_active", True)

                    col_a, col_b = st.columns(2)
                    with col_a:
                        toggle_label = "❌ Deactivate" if is_currently_active else "✅ Activate"
                        if st.button(toggle_label, use_container_width=True, key="toggle_btn"):
                            if is_currently_active:
                                # Deactivate
                                r = httpx.delete(f"{BACKEND_URL}/auth/admin/users/{sel_user}",
                                                 headers=headers, timeout=10)
                            else:
                                # Re-activate
                                r = httpx.patch(f"{BACKEND_URL}/auth/admin/users/{sel_user}/activate",
                                                headers=headers, timeout=10)
                            if r.status_code == 200:
                                st.success(r.json().get("message","Done"))
                                st.rerun()
                            else:
                                st.error(r.text)
                    with col_b:
                        if st.button("🗑️ Delete Permanently", type="secondary",
                                     use_container_width=True, key="del_perm_btn"):
                            r = httpx.delete(
                                f"{BACKEND_URL}/auth/admin/users/{sel_user}/permanent",
                                headers=headers, timeout=10)
                            if r.status_code == 200:
                                st.success(f"User '{sel_user}' permanently deleted.")
                                st.rerun()
                            else:
                                st.error(r.text)
                else:
                    st.info("No other users to manage.")
        else:
            st.info("No users found.")
    else:
        st.error("Could not load user list.")

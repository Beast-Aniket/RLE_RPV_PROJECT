import sqlite3
from pathlib import Path
from tempfile import NamedTemporaryFile

import pandas as pd
import streamlit as st
from dbfread import DBF

from db import csv_bytes, df_query, dump_db, get_conn, log_action
from import_config import COLUMN_ALIASES, REQUIRED_FIELDS
from marks_utils import build_marks_payload
from ui_utils import clean_text, metric_cards, page_header


def _normalize_columns(df: pd.DataFrame) -> pd.DataFrame:
    rename = {}
    lowmap = {str(column).lower().strip(): column for column in df.columns}
    for target, aliases in COLUMN_ALIASES.items():
        for alias in aliases:
            if alias.lower() in lowmap:
                rename[lowmap[alias.lower()]] = target
                break
    return df.rename(columns=rename)


def _safe_float(value):
    try:
        if value in (None, ""):
            return None
        return float(value)
    except Exception:
        return None


def _calc_cgpi(row):
    values = [row.get(f"sem{i}_gpi") for i in range(1, 7)]
    values = [value for value in values if value is not None]
    return round(sum(values) / len(values), 2) if values else None


def _faculty_options():
    faculties = df_query(
        """
        SELECT faculty FROM users WHERE faculty IS NOT NULL AND TRIM(faculty) <> ''
        UNION
        SELECT faculty FROM exams WHERE faculty IS NOT NULL AND TRIM(faculty) <> ''
        ORDER BY faculty
        """
    )
    if faculties.empty:
        return []
    return sorted(
        {clean_text(value) for value in faculties["faculty"].dropna().tolist() if clean_text(value)},
        key=str.lower,
    )


def _course_catalog(search_text: str = "", faculty: str = "") -> pd.DataFrame:
    sql = "SELECT id, exam_name, program_code, faculty FROM exams"
    clauses = []
    params = []
    if clean_text(faculty):
        clauses.append("LOWER(TRIM(faculty)) = LOWER(TRIM(?))")
        params.append(clean_text(faculty))
    if clean_text(search_text):
        clauses.append("(exam_name LIKE ? OR program_code LIKE ?)")
        like = f"%{clean_text(search_text)}%"
        params.extend([like, like])
    if clauses:
        sql += " WHERE " + " AND ".join(clauses)
    sql += " ORDER BY faculty, exam_name, program_code"
    return df_query(sql, tuple(params))


def _load_upload(file) -> pd.DataFrame:
    suffix = file.name.lower()
    if suffix.endswith(".csv"):
        return pd.read_csv(file, dtype=str).fillna("")
    if suffix.endswith(".xlsx"):
        return pd.read_excel(file, dtype=str).fillna("")
    with NamedTemporaryFile(delete=False, suffix=".dbf") as temp_file:
        temp_file.write(file.getbuffer())
        rows = list(DBF(temp_file.name, load=True))
    return pd.DataFrame(rows).fillna("")


def render(user):
    page_header(
        "CCF Control Center",
        "Manage users, reusable course mappings, sessions, and uploads from one professional workflow.",
        badge="All faculties",
    )

    metric_cards(
        [
            {
                "label": "Active Users",
                "value": int(df_query("SELECT COUNT(*) count FROM users WHERE active=1").iloc[0]["count"]),
                "note": "Current enabled accounts across all roles.",
            },
            {
                "label": "Sessions",
                "value": int(df_query("SELECT COUNT(*) count FROM sessions").iloc[0]["count"]),
                "note": "Configured academic sessions.",
            },
            {
                "label": "Courses",
                "value": int(df_query("SELECT COUNT(*) count FROM exams").iloc[0]["count"]),
                "note": "Reusable course and program mappings.",
            },
            {
                "label": "Student Records",
                "value": int(df_query("SELECT COUNT(*) count FROM students").iloc[0]["count"]),
                "note": "Uploaded result rows currently stored.",
            },
        ]
    )

    user_tab, course_tab, upload_tab, audit_tab = st.tabs(
        ["User Access", "Sessions & Courses", "Upload Results", "Audit Trail"]
    )

    with user_tab:
        faculties = _faculty_options()
        st.markdown(
            "<div class='panel-note'>Faculty is required for Clerk, Admin, and Final users so each faculty can only see its own data.</div>",
            unsafe_allow_html=True,
        )

        with st.form("ccf_create_user_form", clear_on_submit=True):
            cols = st.columns(4)
            username = cols[0].text_input("Username")
            password = cols[1].text_input("Password")
            role = cols[2].selectbox("Role", ["CLERK", "ADMIN", "FINAL"])
            active = cols[3].checkbox("Active", value=True)
            fac_cols = st.columns(2)
            selected_faculty = fac_cols[0].selectbox(
                "Existing faculty",
                [""] + faculties,
                help="Pick an existing faculty when possible.",
            )
            new_faculty = fac_cols[1].text_input("Or add new faculty")
            create_user = st.form_submit_button("Create user", type="primary")

        if create_user:
            faculty = clean_text(new_faculty) or clean_text(selected_faculty)
            if not clean_text(username) or not clean_text(password):
                st.error("Username and password are required.")
            elif role in {"CLERK", "ADMIN", "FINAL"} and not faculty:
                st.error("Please assign a faculty to this user.")
            else:
                try:
                    with get_conn() as conn:
                        conn.execute(
                            "INSERT INTO users(username,password,role,faculty,active) VALUES(?,?,?,?,?)",
                            (clean_text(username), password, role, faculty or None, int(active)),
                        )
                    log_action(
                        user["username"],
                        "USER_CREATED",
                        "users",
                        clean_text(username),
                        {"role": role, "faculty": faculty, "active": active},
                    )
                    st.success("User created successfully.")
                    st.rerun()
                except sqlite3.IntegrityError:
                    st.error("This username already exists.")

        users = df_query("SELECT id, username, role, faculty, active, created_at FROM users ORDER BY role, username")
        st.subheader("Existing Users")
        st.dataframe(users, use_container_width=True, hide_index=True)

        if not users.empty:
            user_options = users["id"].tolist()
            selected_user_id = st.selectbox(
                "Select user to edit",
                user_options,
                format_func=lambda value: f"{users[users.id == value].iloc[0]['username']} ({users[users.id == value].iloc[0]['role']})",
                key="ccf_edit_user_id",
            )
            target = users[users["id"] == selected_user_id].iloc[0]
            current_faculty = clean_text(target["faculty"])
            faculty_choices = [""] + faculties
            default_faculty_index = faculty_choices.index(current_faculty) if current_faculty in faculty_choices else 0

            edit_cols = st.columns(4)
            new_password = edit_cols[0].text_input("New password", key=f"ccf_password_{selected_user_id}")
            new_role = edit_cols[1].selectbox(
                "Role",
                ["CCF", "CLERK", "ADMIN", "FINAL"],
                index=["CCF", "CLERK", "ADMIN", "FINAL"].index(target["role"]),
                key=f"ccf_role_{selected_user_id}",
            )
            selected_existing_faculty = edit_cols[2].selectbox(
                "Existing faculty",
                faculty_choices,
                index=default_faculty_index,
                key=f"ccf_existing_faculty_{selected_user_id}",
            )
            entered_faculty = edit_cols[3].text_input(
                "Or update faculty",
                value=current_faculty if current_faculty not in faculty_choices else "",
                key=f"ccf_new_faculty_{selected_user_id}",
            )
            is_active = st.checkbox(
                "Active account",
                value=bool(target["active"]),
                key=f"ccf_active_{selected_user_id}",
            )
            final_faculty = clean_text(entered_faculty) or clean_text(selected_existing_faculty)

            action_cols = st.columns(3)
            if action_cols[0].button("Update user", type="primary", key=f"ccf_update_{selected_user_id}"):
                if target["username"] == "BEAST" and (new_role != "CCF" or not is_active):
                    st.error("BEAST must remain an active CCF user.")
                elif new_role != "CCF" and not final_faculty:
                    st.error("Faculty is required for this role.")
                else:
                    with get_conn() as conn:
                        conn.execute(
                            "UPDATE users SET password=COALESCE(NULLIF(?,''), password), role=?, faculty=?, active=? WHERE id=?",
                            (new_password, new_role, final_faculty or None, int(is_active), selected_user_id),
                        )
                    log_action(
                        user["username"],
                        "USER_UPDATED",
                        "users",
                        str(selected_user_id),
                        {"role": new_role, "faculty": final_faculty, "active": is_active},
                    )
                    st.success("User updated.")
                    st.rerun()

            if action_cols[1].button("Disable", key=f"ccf_disable_{selected_user_id}"):
                if target["username"] == "BEAST":
                    st.error("BEAST cannot be disabled.")
                else:
                    with get_conn() as conn:
                        conn.execute("UPDATE users SET active=0 WHERE id=?", (selected_user_id,))
                    log_action(user["username"], "USER_DISABLED", "users", str(selected_user_id))
                    st.success("User disabled.")
                    st.rerun()

            if action_cols[2].button("Delete", key=f"ccf_delete_{selected_user_id}"):
                if target["username"] == "BEAST":
                    st.error("Cannot delete BEAST.")
                else:
                    with get_conn() as conn:
                        conn.execute("DELETE FROM users WHERE id=?", (selected_user_id,))
                    log_action(user["username"], "USER_DELETED", "users", str(selected_user_id))
                    st.success("User deleted.")
                    st.rerun()

    with course_tab:
        faculties = _faculty_options()
        left, right = st.columns(2)

        with left:
            st.subheader("Session Setup")
            with st.form("ccf_create_session_form", clear_on_submit=True):
                session_name = st.text_input("New session")
                create_session = st.form_submit_button("Create session", type="primary")
            if create_session:
                session_name = clean_text(session_name)
                if not session_name:
                    st.error("Session name is required.")
                else:
                    with get_conn() as conn:
                        conn.execute(
                            "INSERT OR IGNORE INTO sessions(name, created_by) VALUES(?, ?)",
                            (session_name, user["id"]),
                        )
                    log_action(user["username"], "SESSION_CREATED", "sessions", session_name)
                    st.success("Session saved.")
                    st.rerun()

            sessions = df_query("SELECT id, name, created_at FROM sessions ORDER BY name")
            st.dataframe(sessions, use_container_width=True, hide_index=True)

        with right:
            st.subheader("Course Catalog")
            with st.form("ccf_create_course_form", clear_on_submit=True):
                course_cols = st.columns(2)
                course_name = course_cols[0].text_input("Course / Exam name")
                program_code = course_cols[1].text_input("Program code")
                faculty_cols = st.columns(2)
                existing_course_faculty = faculty_cols[0].selectbox("Existing faculty", [""] + faculties)
                new_course_faculty = faculty_cols[1].text_input("Or add new faculty")
                create_course = st.form_submit_button("Add course", type="primary")
            if create_course:
                course_faculty = clean_text(new_course_faculty) or clean_text(existing_course_faculty)
                if not clean_text(course_name) or not clean_text(program_code) or not course_faculty:
                    st.error("Course name, program code, and faculty are required.")
                else:
                    with get_conn() as conn:
                        conn.execute(
                            "INSERT OR IGNORE INTO exams(exam_name, program_code, faculty) VALUES(?,?,?)",
                            (clean_text(course_name), clean_text(program_code), course_faculty),
                        )
                    log_action(
                        user["username"],
                        "EXAM_CREATED",
                        "exams",
                        f"{clean_text(course_name)}-{clean_text(program_code)}",
                        {"faculty": course_faculty},
                    )
                    st.success("Course saved and ready for reuse in uploads.")
                    st.rerun()

        st.markdown(
            "<div class='panel-note'>Search and reuse a saved course here. This lets you upload data for a course without creating fresh exam names every time.</div>",
            unsafe_allow_html=True,
        )
        filter_cols = st.columns([2, 1])
        course_search = filter_cols[0].text_input("Search course name or program code", key="ccf_course_search")
        faculty_filter = filter_cols[1].selectbox(
            "Faculty filter",
            ["All faculties"] + faculties,
            key="ccf_course_filter",
        )
        course_catalog = _course_catalog(
            course_search,
            "" if faculty_filter == "All faculties" else faculty_filter,
        )
        if course_catalog.empty:
            st.info("No course mapping found for the current search.")
        else:
            st.dataframe(
                course_catalog.rename(columns={"exam_name": "course_name"}),
                use_container_width=True,
                hide_index=True,
            )

    with upload_tab:
        sessions = df_query("SELECT id, name FROM sessions ORDER BY name")
        faculties = _faculty_options()
        st.markdown(
            "<div class='panel-note'>The importer now accepts sheets like your sample marks file, including SGP1-SGP6, CGPA, GCGPA, and the subject columns such as P1_CD, P1_T, P1_I, GR1, GP1, and CR1. These extra fields are stored and shown on the review screens.</div>",
            unsafe_allow_html=True,
        )

        sample_path = Path("sample_import_standard.csv")
        if sample_path.exists():
            sample_cols = st.columns([1, 2])
            sample_cols[0].download_button(
                "Download sample import CSV",
                sample_path.read_bytes(),
                sample_path.name,
                "text/csv",
                key="ccf_sample_import_csv",
            )
            sample_cols[1].caption(
                "This sample mirrors the MS6MRK-style import pattern with subject columns, SGPI values, CGPA/GCGPA, RSLT, and RES."
            )
        if sessions.empty:
            st.info("Create a session first in the Sessions & Courses tab.")
        elif not faculties:
            st.info("Add at least one faculty and course before uploading data.")
        else:
            upload_cols = st.columns(3)
            session_id = upload_cols[0].selectbox(
                "Session",
                sessions["id"].tolist(),
                format_func=lambda value: sessions[sessions.id == value].iloc[0]["name"],
                key="ccf_upload_session_id",
            )
            upload_faculty = upload_cols[1].selectbox("Faculty", faculties, key="ccf_upload_faculty")
            upload_search = upload_cols[2].text_input("Search course", key="ccf_upload_course_search")

            course_options = _course_catalog(upload_search, upload_faculty)
            if course_options.empty:
                st.warning("No matching course found. Add the course in the Sessions & Courses tab first.")
            else:
                selected_course_id = st.selectbox(
                    "Select course",
                    course_options["id"].tolist(),
                    format_func=lambda value: (
                        f"{course_options[course_options.id == value].iloc[0]['exam_name']} "
                        f"({course_options[course_options.id == value].iloc[0]['program_code']})"
                    ),
                    key="ccf_upload_course_id",
                )
                selected_course = course_options[course_options["id"] == selected_course_id].iloc[0]
                st.caption(
                    f"Uploading into {selected_course['exam_name']} ({selected_course['program_code']}) for {selected_course['faculty']}."
                )
                file = st.file_uploader("Upload CSV, XLSX, or DBF", type=["csv", "xlsx", "dbf"], key="ccf_upload_file")

                if st.button("Process upload", type="primary"):
                    if not file:
                        st.error("Please choose a file to upload.")
                    else:
                        data = _load_upload(file)
                        data = _normalize_columns(data)

                        for column in [f"sem{i}_gpi" for i in range(1, 7)] + ["cgpi", "gcgpi"]:
                            if column in data.columns:
                                data[column] = data[column].map(_safe_float)

                        inserted = 0
                        skipped = 0
                        with get_conn() as conn:
                            for _, row in data.iterrows():
                                if any(pd.isna(row.get(required)) or str(row.get(required)).strip() == "" for required in REQUIRED_FIELDS):
                                    skipped += 1
                                    continue

                                values = {
                                    key: row.get(key)
                                    for key in ["name", "prn", "seat_no", "sex", "remark", "result_status", "gcgpi"]
                                }
                                for index in range(1, 7):
                                    values[f"sem{index}_gpi"] = _safe_float(row.get(f"sem{index}_gpi"))
                                cgpi_value = _safe_float(row.get("cgpi"))
                                values["cgpi"] = cgpi_value if cgpi_value is not None else _calc_cgpi(values)
                                marks_payload = build_marks_payload(row)

                                conn.execute(
                                    """
                                    INSERT INTO students(
                                        session_id, exam_id, faculty, name, prn, seat_no, sex,
                                        sem1_gpi, sem2_gpi, sem3_gpi, sem4_gpi, sem5_gpi, sem6_gpi,
                                        cgpi, gcgpi, remark, result_status, marks_payload
                                    )
                                    VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
                                    ON CONFLICT(session_id, exam_id, prn, seat_no) DO UPDATE SET
                                        name=excluded.name,
                                        sex=excluded.sex,
                                        sem1_gpi=excluded.sem1_gpi,
                                        sem2_gpi=excluded.sem2_gpi,
                                        sem3_gpi=excluded.sem3_gpi,
                                        sem4_gpi=excluded.sem4_gpi,
                                        sem5_gpi=excluded.sem5_gpi,
                                        sem6_gpi=excluded.sem6_gpi,
                                        cgpi=excluded.cgpi,
                                        gcgpi=excluded.gcgpi,
                                        remark=excluded.remark,
                                        result_status=excluded.result_status,
                                        marks_payload=excluded.marks_payload,
                                        updated_at=CURRENT_TIMESTAMP
                                    """,
                                    (
                                        session_id,
                                        int(selected_course["id"]),
                                        clean_text(selected_course["faculty"]),
                                        clean_text(values["name"]),
                                        str(values["prn"]),
                                        str(values["seat_no"]),
                                        str(values["sex"]) if values["sex"] not in (None, "") else None,
                                        values["sem1_gpi"],
                                        values["sem2_gpi"],
                                        values["sem3_gpi"],
                                        values["sem4_gpi"],
                                        values["sem5_gpi"],
                                        values["sem6_gpi"],
                                        values["cgpi"],
                                        _safe_float(values["gcgpi"]),
                                        values["remark"],
                                        values["result_status"],
                                        marks_payload,
                                    ),
                                )
                                inserted += 1

                        log_action(
                            user["username"],
                            "UPLOAD_STUDENTS",
                            "students",
                            f"session:{session_id},exam:{int(selected_course['id'])}",
                            {
                                "inserted": inserted,
                                "skipped": skipped,
                                "faculty": clean_text(selected_course["faculty"]),
                                "source_file": file.name,
                            },
                        )
                        dump_db()
                        st.success(f"Upload complete. Inserted or updated: {inserted}. Skipped rows: {skipped}.")

    with audit_tab:
        audits = df_query("SELECT id, actor, action, entity_type, entity_id, created_at FROM audit_logs ORDER BY id DESC")
        st.dataframe(audits.head(250), use_container_width=True, hide_index=True)
        st.download_button("Download full audit CSV", csv_bytes(audits), "audit_logs.csv", "text/csv")





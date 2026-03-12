import sqlite3

import pandas as pd
import streamlit as st

from db import df_query, get_conn, log_action
from marks_utils import READ_ONLY_DISPLAY_COLUMNS, build_student_update, flatten_student_record, flatten_students_df
from ui_utils import faculty_match, metric_cards, page_header, require_faculty, selectable_editor


REQUEST_LABELS = {
    "SUBMITTED_BY_CLERK": "Pending admin review",
    "ADMIN_APPROVED": "Approved",
    "ADMIN_REJECTED": "Rejected",
    "ADMIN_SUGGESTED_EDIT": "Needs revision",
}

STATUS_TRACKED_REQUESTS = ["ADMIN_APPROVED", "ADMIN_SUGGESTED_EDIT"]
STATUS_FILTER_OPTIONS = {
    "Approved + Needs revision": STATUS_TRACKED_REQUESTS,
    "Approved only": ["ADMIN_APPROVED"],
    "Needs revision only": ["ADMIN_SUGGESTED_EDIT"],
}


def _request_summary(requests: pd.DataFrame):
    return [
        {
            "label": "Total Requests",
            "value": len(requests),
            "note": "All requests you have submitted so far.",
        },
        {
            "label": "Pending",
            "value": int((requests["status"] == "SUBMITTED_BY_CLERK").sum()) if not requests.empty else 0,
            "note": "Waiting for admin action.",
        },
        {
            "label": "Approved",
            "value": int((requests["status"] == "ADMIN_APPROVED").sum()) if not requests.empty else 0,
            "note": "Approved and moved ahead.",
        },
        {
            "label": "Needs Attention",
            "value": int(requests["status"].isin(["ADMIN_REJECTED", "ADMIN_SUGGESTED_EDIT"]).sum()) if not requests.empty else 0,
            "note": "Rejected or sent back for corrections.",
        },
    ]


def _filter_students(students: pd.DataFrame, search_text: str) -> pd.DataFrame:
    term = search_text.strip()
    if not term or students.empty:
        return students
    mask = (
        students["prn"].fillna("").astype(str).str.contains(term, case=False, regex=False)
        | students["seat_no"].fillna("").astype(str).str.contains(term, case=False, regex=False)
        | students["name"].fillna("").astype(str).str.contains(term, case=False, regex=False)
    )
    return students[mask].reset_index(drop=True)


def _filter_requests_by_prn(requests: pd.DataFrame, prn_text: str, statuses: list[str] | None = None) -> pd.DataFrame:
    filtered = requests.copy()
    if statuses:
        filtered = filtered[filtered["status"].isin(statuses)]
    term = prn_text.strip()
    if term and not filtered.empty:
        filtered = filtered[filtered["prn"].fillna("").astype(str).str.contains(term, case=False, regex=False)]
    return filtered.reset_index(drop=True)


def _open_request(request_id: int):
    st.session_state["clerk_request_id"] = request_id
    st.session_state["clerk_view"] = "request_detail"
    st.rerun()


def _clerk_form_key(student_id: int, prefix: str) -> str:
    nonce = st.session_state.get("clerk_form_nonce", 0)
    return f"{prefix}_{student_id}_{nonce}"


def _reset_clerk_student_form():
    st.session_state["clerk_form_nonce"] = st.session_state.get("clerk_form_nonce", 0) + 1


def _render_request_detail(requests: pd.DataFrame):
    if st.button("Home", key="clerk_home_button"):
        st.session_state["clerk_view"] = "home"
        st.session_state.pop("clerk_request_id", None)
        st.rerun()

    request_id = st.session_state.get("clerk_request_id")
    selected_request = requests[requests["request_id"] == request_id]
    if selected_request.empty:
        st.warning("The selected request is no longer available.")
        st.session_state["clerk_view"] = "home"
        st.session_state.pop("clerk_request_id", None)
        return

    row = selected_request.iloc[0]
    st.subheader(f"Request #{int(row['request_id'])}")
    info_cols = st.columns(4)
    info_cols[0].metric("Status", REQUEST_LABELS.get(row["status"], row["status"]))
    info_cols[1].metric("Session", row["session_name"])
    info_cols[2].metric("Course", row["exam_name"])
    info_cols[3].metric("Student", row["student_name"])
    st.write(f"PRN: {row['prn']} | Seat No: {row['seat_no']}")
    st.write(f"Remark: {row['remark'] or '-'}")
    st.write(f"Result Status: {row['result_status'] or '-'}")
    st.write(f"Clerk Comment: {row['clerk_comment'] or '-'}")
    st.write(f"Admin Comment: {row['admin_comment'] or '-'}")
    st.write(f"RD: {row.get('rd') or '-'} | AD: {row.get('ad') or '-'} | MEMO: {row.get('memo') or '-'}")
    st.write(f"Created: {row['created_at']}")
    st.write(f"Last Updated: {row['updated_at']}")
    st.dataframe(pd.DataFrame([flatten_student_record(row.to_dict())]), use_container_width=True, hide_index=True)


def _render_student_update_tab(user, faculty, sessions: pd.DataFrame, exams: pd.DataFrame):
    st.markdown(
        "<div class='panel-note'>Use this tab only for student record changes and submission. Search the student, edit the flattened record, review the automatic CGPA and REMARK preview, and then send the request to admin.</div>",
        unsafe_allow_html=True,
    )

    if sessions.empty or exams.empty:
        st.info("No session or faculty-mapped course is available yet. Ask the CCF user to create them first.")
        return

    filter_cols = st.columns(3)
    session_id = filter_cols[0].selectbox(
        "Session",
        sessions["id"].tolist(),
        format_func=lambda value: sessions[sessions.id == value].iloc[0]["name"],
        key="clerk_session_id",
    )
    exam_id = filter_cols[1].selectbox(
        "Course",
        exams["id"].tolist(),
        format_func=lambda value: (
            f"{exams[exams.id == value].iloc[0]['exam_name']} "
            f"({exams[exams.id == value].iloc[0]['program_code']})"
        ),
        key="clerk_exam_id",
    )
    search_text = filter_cols[2].text_input("Search by PRN, Seat No, or Name", key="clerk_student_search")

    students = df_query(
        f"""
        SELECT s.*
        FROM students s
        JOIN exams e ON e.id = s.exam_id
        WHERE {faculty_match('s.faculty')}
          AND {faculty_match('e.faculty')}
          AND s.session_id = ?
          AND s.exam_id = ?
        ORDER BY s.name
        """,
        (faculty, faculty, session_id, exam_id),
    )
    students = _filter_students(students, search_text)

    st.subheader("Student Update Queue")
    if students.empty:
        st.info("No student rows match this selection yet.")
        return

    flattened_students = flatten_students_df(students)
    st.dataframe(flattened_students, use_container_width=True, hide_index=True)

    student_id = st.selectbox(
        "Select student",
        students["id"].tolist(),
        format_func=lambda value: f"{students[students.id == value].iloc[0]['name']} ({value})",
        key="clerk_student_id",
    )
    student = students[students["id"] == student_id].iloc[0].to_dict()
    selected_flat = flatten_student_record(student)

    st.markdown("**Editable Student Record**")
    editor_key = _clerk_form_key(student_id, "clerk_editor")
    cgpa_preview_key = _clerk_form_key(student_id, "clerk_cgpa_preview")
    remark_preview_key = _clerk_form_key(student_id, "clerk_remark_preview")
    comment_key = _clerk_form_key(student_id, "clerk_comment")
    submit_key = _clerk_form_key(student_id, "clerk_submit")
    submit_lock_key = f"clerk_submit_lock_{student_id}"

    edited_df = st.data_editor(
        pd.DataFrame([selected_flat]),
        key=editor_key,
        hide_index=True,
        use_container_width=True,
        disabled=list(READ_ONLY_DISPLAY_COLUMNS),
    )
    edited_row = edited_df.iloc[0].to_dict()
    update_preview = build_student_update(student, edited_row)

    preview_cols = st.columns(2)
    preview_cols[0].text_input(
        "Auto CGPA after save",
        value=str(update_preview["preview_row"].get("CGPA") or ""),
        disabled=True,
        key=cgpa_preview_key,
    )
    preview_cols[1].text_input(
        "Auto REMARK after save",
        value=update_preview["remark_summary"],
        disabled=True,
        key=remark_preview_key,
    )
    comment = st.text_area("Clerk comment", key=comment_key)
    meta_cols = st.columns(3)
    rd_value = meta_cols[0].text_input("RD", key=_clerk_form_key(student_id, "clerk_rd"))
    ad_value = meta_cols[1].text_input("AD", key=_clerk_form_key(student_id, "clerk_ad"))
    memo_value = meta_cols[2].text_input("MEMO", key=_clerk_form_key(student_id, "clerk_memo"))

    if st.button(
        "Save + Submit to Admin",
        type="primary",
        key=submit_key,
        disabled=st.session_state.get(submit_lock_key, False),
    ):
        st.session_state[submit_lock_key] = True
        updates = update_preview["core_updates"]
        try:
            with get_conn() as conn:
                existing_request = conn.execute(
                    """
                    SELECT id
                    FROM edit_requests
                    WHERE student_id=? AND clerk_id=? AND faculty=? AND status='SUBMITTED_BY_CLERK'
                      AND created_at >= datetime('now', '-10 seconds')
                    ORDER BY id DESC
                    LIMIT 1
                    """,
                    (student_id, user["id"], faculty),
                ).fetchone()
                if existing_request:
                    st.session_state[submit_lock_key] = False
                    _reset_clerk_student_form()
                    st.info("This request was already submitted. The form has been reset to avoid duplicate requests.")
                    st.rerun()

                conn.execute(
                    f"""
                    UPDATE students
                    SET name=?, prn=?, seat_no=?, sex=?,
                        sem1_gpi=?, sem2_gpi=?, sem3_gpi=?, sem4_gpi=?, sem5_gpi=?, sem6_gpi=?,
                        cgpi=?, gcgpi=?, result_status=?, remark=?, marks_payload=?, updated_at=CURRENT_TIMESTAMP
                    WHERE id=? AND {faculty_match('faculty')}
                    """,
                    (
                        updates["name"],
                        updates["prn"],
                        updates["seat_no"],
                        updates["sex"],
                        updates["sem1_gpi"],
                        updates["sem2_gpi"],
                        updates["sem3_gpi"],
                        updates["sem4_gpi"],
                        updates["sem5_gpi"],
                        updates["sem6_gpi"],
                        updates["cgpi"],
                        updates["gcgpi"],
                        updates["result_status"],
                        updates["remark"],
                        update_preview["marks_payload"],
                        student_id,
                        faculty,
                    ),
                )
                conn.execute(
                    "INSERT INTO edit_requests(student_id, clerk_id, faculty, status, clerk_comment, rd, ad, memo) VALUES(?,?,?,?,?,?,?,?)",
                    (student_id, user["id"], faculty, "SUBMITTED_BY_CLERK", comment, rd_value, ad_value, memo_value),
                )
        except sqlite3.IntegrityError:
            st.session_state[submit_lock_key] = False
            st.error("This PRN and Seat No combination already exists for the selected session and course.")
            return

        st.session_state[submit_lock_key] = False
        _reset_clerk_student_form()
        log_action(
            user["username"],
            "CLERK_SUBMITTED",
            "edit_requests",
            str(student_id),
            {
                "comment": comment,
                "faculty": faculty,
                "rd": rd_value,
                "ad": ad_value,
                "memo": memo_value,
                "remark": update_preview["remark_summary"],
                "cgpa": update_preview["preview_row"].get("CGPA"),
            },
        )
        st.success("Request submitted to admin.")
        st.session_state["clerk_view"] = "home"
        st.rerun()


def _render_request_table(requests: pd.DataFrame, editor_key: str, open_button_key: str, empty_message: str):
    if requests.empty:
        st.info(empty_message)
        return

    request_table = requests[
        [
            "request_id",
            "session_name",
            "exam_name",
            "program_code",
            "student_name",
            "prn",
            "seat_no",
            "status",
            "created_at",
            "updated_at",
        ]
    ].copy()
    request_table["status"] = request_table["status"].map(lambda value: REQUEST_LABELS.get(value, value))
    selected_rows = selectable_editor(request_table, editor_key, label="Open")
    if len(selected_rows) > 1:
        st.info("More than one request is selected. The first selected request will open.")
    if st.button("Open selected request", disabled=selected_rows.empty, key=open_button_key):
        _open_request(int(selected_rows.iloc[0]["request_id"]))


def _render_request_history_tab(requests: pd.DataFrame):
    st.markdown(
        "<div class='panel-note'>This tab shows your full request history. Open any request to review comments, timestamps, and the flattened student snapshot sent through the workflow.</div>",
        unsafe_allow_html=True,
    )
    _render_request_table(requests, "clerk_request_selector", "clerk_open_selected", "You have not submitted any requests yet.")


def _render_status_check_tab(requests: pd.DataFrame):
    st.markdown(
        "<div class='panel-note'>Use this tab to quickly check only the requests that matter for follow-up: approved requests and requests sent back for edits. Search by PRN to find a student faster.</div>",
        unsafe_allow_html=True,
    )

    controls = st.columns(2)
    prn_search = controls[0].text_input("Search by PRN", key="clerk_status_prn_search")
    status_option = controls[1].selectbox(
        "Status",
        list(STATUS_FILTER_OPTIONS.keys()),
        key="clerk_status_filter",
    )

    tracked_requests = _filter_requests_by_prn(requests, prn_search, STATUS_FILTER_OPTIONS[status_option])
    metric_cards(
        [
            {
                "label": "Tracked Requests",
                "value": len(tracked_requests),
                "note": "Approved or needs revision after your filters.",
            },
            {
                "label": "Approved",
                "value": int((tracked_requests["status"] == "ADMIN_APPROVED").sum()) if not tracked_requests.empty else 0,
                "note": "Ready to move ahead.",
            },
            {
                "label": "Needs Revision",
                "value": int((tracked_requests["status"] == "ADMIN_SUGGESTED_EDIT").sum()) if not tracked_requests.empty else 0,
                "note": "Sent back by admin for changes.",
            },
        ]
    )

    _render_request_table(
        tracked_requests,
        "clerk_status_request_selector",
        "clerk_status_open_selected",
        "No approved or suggested-edit requests match this PRN search.",
    )


def render(user):
    faculty = require_faculty(user)
    page_header(
        "Clerk Workspace",
        "Work in separate tabs for student corrections, full request history, and quick status checks so the clerk screen stays easier to navigate.",
        badge=faculty or "Faculty not assigned",
    )
    if not faculty:
        return

    sessions = df_query("SELECT id, name FROM sessions ORDER BY name")
    exams = df_query(
        f"""
        SELECT id, exam_name, program_code
        FROM exams
        WHERE {faculty_match('faculty')}
        ORDER BY exam_name, program_code
        """,
        (faculty,),
    )
    requests = df_query(
        f"""
        SELECT
            er.id AS request_id,
            er.status,
            er.created_at,
            er.updated_at,
            er.clerk_comment,
            er.admin_comment,
            er.rd,
            er.ad,
            er.memo,
            se.name AS session_name,
            e.exam_name,
            e.program_code,
            s.id AS student_id,
            s.name AS student_name,
            s.prn,
            s.seat_no,
            s.sem1_gpi,
            s.sem2_gpi,
            s.sem3_gpi,
            s.sem4_gpi,
            s.sem5_gpi,
            s.sem6_gpi,
            s.cgpi,
            s.gcgpi,
            s.remark,
            s.result_status,
            s.marks_payload
        FROM edit_requests er
        JOIN students s ON s.id = er.student_id
        JOIN sessions se ON se.id = s.session_id
        JOIN exams e ON e.id = s.exam_id
        WHERE er.clerk_id = ?
          AND {faculty_match('er.faculty')}
          AND {faculty_match('s.faculty')}
          AND {faculty_match('e.faculty')}
        ORDER BY er.id DESC
        """,
        (user["id"], faculty, faculty, faculty),
    )

    metric_cards(_request_summary(requests))

    if st.session_state.get("clerk_view") == "request_detail":
        _render_request_detail(requests)
        return

    update_tab, history_tab, status_tab = st.tabs(["Student Updates", "My Requests", "Status Check"])

    with update_tab:
        _render_student_update_tab(user, faculty, sessions, exams)

    with history_tab:
        _render_request_history_tab(requests)

    with status_tab:
        _render_status_check_tab(requests)

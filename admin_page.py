import io
import zipfile
from pathlib import Path

import pandas as pd
import streamlit as st

from db import csv_bytes, df_query, dump_db, excel_bytes, get_conn, log_action
from marks_utils import build_request_export_df, render_marksheet_sections
from pdf_gen import generate_letter
from ui_utils import faculty_match, page_header, require_faculty, selectable_editor


REQUEST_LABELS = {
    "SUBMITTED_BY_CLERK": "Pending",
    "ADMIN_APPROVED": "Approved",
    "ADMIN_REJECTED": "Rejected",
    "ADMIN_SUGGESTED_EDIT": "Needs clerk revision",
}

ALL_COURSES = "All courses"
ALL_DATES = "All dates"
ADMIN_TAB_SPECS = [
    ("Pending", ("SUBMITTED_BY_CLERK",)),
    ("Approved", ("ADMIN_APPROVED",)),
    ("Rejected", ("ADMIN_REJECTED", "ADMIN_SUGGESTED_EDIT")),
]


def _reset_admin_filters():
    st.session_state["admin_exam_filter"] = ALL_COURSES
    st.session_state["admin_date_filter"] = ALL_DATES



def _available_dates(values: pd.Series) -> list[str]:
    if values.empty:
        return []
    parsed = pd.to_datetime(values, errors="coerce").dt.date.dropna()
    return sorted({value.isoformat() for value in parsed.tolist()}, reverse=True)



def _existing_pdf_paths(frame: pd.DataFrame) -> list[Path]:
    paths = []
    seen = set()
    series = frame["file_path"] if "file_path" in frame.columns else pd.Series(dtype=str)
    for file_path in series.dropna().tolist():
        path = Path(file_path)
        if not path.exists():
            continue
        resolved = str(path.resolve())
        if resolved in seen:
            continue
        seen.add(resolved)
        paths.append(path)
    return paths



def _pdf_payload(paths: list[Path], zip_name: str) -> tuple[bytes, str, str]:
    if len(paths) == 1:
        return paths[0].read_bytes(), paths[0].name, "application/pdf"

    zip_buffer = io.BytesIO()
    with zipfile.ZipFile(zip_buffer, "w") as archive:
        for path in paths:
            archive.write(path, arcname=path.name)
    return zip_buffer.getvalue(), zip_name, "application/zip"



def _tab_title(label: str, frame: pd.DataFrame) -> str:
    return f"{label} ({len(frame)})"



def _render_review_queue(queue_frame: pd.DataFrame, user: dict, faculty: str, key_prefix: str):
    export_frame = queue_frame[
        [
            "request_id",
            "student_name",
            "prn",
            "seat_no",
            "session_name",
            "exam_name",
            "program_code",
            "status",
            "created_at",
            "updated_at",
        ]
    ].copy()
    export_frame["status"] = export_frame["status"].map(lambda value: REQUEST_LABELS.get(value, value))
    detailed_export = build_request_export_df(queue_frame, request_status_labels=REQUEST_LABELS)

    st.subheader("Review Queue")
    select_all = st.checkbox("Select all shown", key=f"{key_prefix}_select_all")
    if export_frame.empty:
        st.info("No requests are available in this tab.")
        selected_rows = export_frame
    elif select_all:
        st.caption("All rows in this tab are selected.")
        st.dataframe(export_frame, use_container_width=True, hide_index=True)
        selected_rows = export_frame.copy()
    else:
        selected_rows = selectable_editor(export_frame, f"{key_prefix}_request_selector", label="Open")

    download_cols = st.columns(2)
    download_cols[0].download_button(
        "Download filtered CSV",
        csv_bytes(export_frame),
        "admin_filtered.csv",
        "text/csv",
        key=f"{key_prefix}_download_csv",
    )
    download_cols[1].download_button(
        "Download filtered Excel",
        excel_bytes(detailed_export),
        "admin_filtered.xlsx",
        key=f"{key_prefix}_download_excel",
    )

    selected_request_ids = selected_rows["request_id"].astype(int).tolist() if not selected_rows.empty else []
    selected_filtered = queue_frame[queue_frame["request_id"].isin(selected_request_ids)]
    selected_pdf_paths = _existing_pdf_paths(selected_filtered)
    filtered_pdf_paths = _existing_pdf_paths(queue_frame)

    pdf_cols = st.columns(2)
    if selected_pdf_paths:
        data, file_name, mime = _pdf_payload(selected_pdf_paths, "admin_selected_pdfs.zip")
        pdf_cols[0].download_button(
            "Download selected PDF" if len(selected_pdf_paths) == 1 else "Download selected PDFs (ZIP)",
            data,
            file_name,
            mime,
            key=f"{key_prefix}_download_selected_pdf",
        )
    else:
        pdf_cols[0].caption("Select rows with generated PDFs to enable selected-PDF download.")

    if filtered_pdf_paths:
        data, file_name, mime = _pdf_payload(filtered_pdf_paths, "admin_filtered_pdfs.zip")
        pdf_cols[1].download_button(
            "Download all filtered PDF" if len(filtered_pdf_paths) == 1 else "Download all filtered PDFs (ZIP)",
            data,
            file_name,
            mime,
            key=f"{key_prefix}_download_filtered_pdf",
        )
    else:
        pdf_cols[1].caption("No generated PDF is available in this tab.")

    if len(selected_rows) > 1:
        st.info("More than one request is selected. The first selected request is shown in the review panel.")

    if selected_rows.empty:
        st.info("Select one row from the queue to review the request details.")
        return

    request_id = int(selected_rows.iloc[0]["request_id"])
    row = queue_frame[queue_frame["request_id"] == request_id].iloc[0].to_dict()
    st.subheader(f"Request #{request_id}")
    info_cols = st.columns(4)
    info_cols[0].metric("Student", row["student_name"])
    info_cols[1].metric("Session", row["session_name"])
    info_cols[2].metric("Course", row["exam_name"])
    info_cols[3].metric("Status", REQUEST_LABELS.get(row["status"], row["status"]))
    st.write(f"PRN: {row['prn']} | Seat No: {row['seat_no']}")
    st.write(f"Remark: {row['remark'] or '-'}")
    st.write(f"Result Status: {row['result_status'] or '-'}")
    st.write(f"Clerk Comment: {row['clerk_comment'] or '-'}")
    st.write(f"RD: {row.get('rd') or '-'} | AD: {row.get('ad') or '-'} | MEMO: {row.get('memo') or '-'}")
    render_marksheet_sections(row, heading_prefix="Imported")
    comment = st.text_area("Admin comment", value=row.get("admin_comment") or "", key=f"{key_prefix}_admin_comment_{request_id}")

    def act(new_status: str):
        with get_conn() as conn:
            conn.execute(
                f"UPDATE edit_requests SET status=?, admin_comment=?, admin_id=?, updated_at=CURRENT_TIMESTAMP WHERE id=? AND {faculty_match('faculty')}",
                (new_status, comment, user["id"], request_id, faculty),
            )
            if new_status == "ADMIN_APPROVED":
                pdf_path = generate_letter(row | {"admin_comment": comment})
                conn.execute(
                    "INSERT OR REPLACE INTO letters(request_id, file_path) VALUES(?, ?)",
                    (request_id, pdf_path),
                )
                conn.execute(
                    "INSERT OR IGNORE INTO final_actions(request_id, final_status, updated_by) VALUES(?,?,?)",
                    (request_id, "PENDING", user["id"]),
                )
        dump_db()
        log_action(
            user["username"],
            f"ADMIN_{new_status.split('_')[1]}",
            "edit_requests",
            str(request_id),
            {"comment": comment, "faculty": faculty},
        )
        st.success(f"Request updated to {REQUEST_LABELS.get(new_status, new_status)}.")
        st.rerun()

    review_actions = st.columns(3)
    if review_actions[0].button("Approve request", type="primary", key=f"{key_prefix}_admin_approve_{request_id}"):
        act("ADMIN_APPROVED")
    if review_actions[1].button("Reject request", key=f"{key_prefix}_admin_reject_{request_id}"):
        act("ADMIN_REJECTED")
    if review_actions[2].button("Send back for edits", key=f"{key_prefix}_admin_suggest_{request_id}"):
        act("ADMIN_SUGGESTED_EDIT")



def render(user):
    faculty = require_faculty(user)
    page_header(
        "Admin Review Hub",
        "Review requests, update their status, and download generated letters for your faculty.",
        badge=faculty or "Faculty not assigned",
    )
    if not faculty:
        return

    base = df_query(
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
            s.id AS student_id,
            s.name AS student_name,
            s.prn,
            s.seat_no,
            s.sex,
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
            s.marks_payload,
            se.name AS session_name,
            e.exam_name,
            e.program_code,
            e.faculty AS exam_faculty,
            l.file_path
        FROM edit_requests er
        JOIN students s ON s.id = er.student_id
        JOIN sessions se ON se.id = s.session_id
        JOIN exams e ON e.id = s.exam_id
        LEFT JOIN letters l ON l.request_id = er.id
        WHERE {faculty_match('er.faculty')}
          AND {faculty_match('s.faculty')}
          AND {faculty_match('e.faculty')}
        ORDER BY er.id DESC
        """,
        (faculty, faculty, faculty),
    )

    if base.empty:
        st.info("No requests are available for this faculty yet.")
        return

    action_cols = st.columns([1, 3])
    if action_cols[0].button("Reset filters", key="admin_reset_filters"):
        _reset_admin_filters()
        st.rerun()
    action_cols[1].caption("Course/date filters stay global, while the tabs split the queue by status.")

    filter_cols = st.columns(2)
    selected_exam = filter_cols[0].selectbox(
        "Course",
        [ALL_COURSES] + sorted(base["exam_name"].unique().tolist()),
        key="admin_exam_filter",
    )
    selected_date = filter_cols[1].selectbox(
        "Request date",
        [ALL_DATES] + _available_dates(base["created_at"]),
        key="admin_date_filter",
    )

    filtered = base.copy()
    if selected_exam != ALL_COURSES:
        filtered = filtered[filtered["exam_name"] == selected_exam]
    if selected_date != ALL_DATES:
        created_dates = pd.to_datetime(filtered["created_at"], errors="coerce").dt.strftime("%Y-%m-%d")
        filtered = filtered[created_dates == selected_date]

    st.caption(f"Showing {len(filtered)} of {len(base)} requests for {faculty}.")
    if filtered.empty:
        st.info("No requests match the current course/date filters.")
        return

    tab_frames = [(label, filtered[filtered["status"].isin(statuses)].copy()) for label, statuses in ADMIN_TAB_SPECS]
    tabs = st.tabs([_tab_title(label, frame) for label, frame in tab_frames])
    for tab, (label, frame) in zip(tabs, tab_frames):
        with tab:
            if label == "Rejected":
                st.caption("This tab includes fully rejected requests and requests sent back for clerk revision.")
            _render_review_queue(frame, user, faculty, f"admin_{label.lower()}")

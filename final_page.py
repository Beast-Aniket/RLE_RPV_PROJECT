import io
import zipfile
from pathlib import Path

import pandas as pd
import streamlit as st

from db import csv_bytes, df_query, dump_db, excel_bytes, get_conn, log_action
from marks_utils import build_request_export_df, render_marksheet_sections
from ui_utils import faculty_match, page_header, require_faculty, selectable_editor


FINAL_LABELS = {
    "PENDING": "Pending",
    "DONE": "Done",
    "QUERY": "Query Raised",
}

ALL_COURSES = "All courses"
ALL_DATES = "All dates"
FINAL_TAB_SPECS = [
    ("Pending", ("PENDING",)),
    ("Approved", ("DONE",)),
    ("Rejected", ("QUERY",)),
]


def _reset_final_filters():
    st.session_state["final_exam_filter"] = ALL_COURSES
    st.session_state["final_date_filter"] = ALL_DATES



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



def _pdf_payload(paths: list[Path]) -> tuple[bytes, str, str]:
    if len(paths) == 1:
        return paths[0].read_bytes(), paths[0].name, "application/pdf"

    zip_buffer = io.BytesIO()
    with zipfile.ZipFile(zip_buffer, "w") as archive:
        for path in paths:
            archive.write(path, arcname=path.name)
    return zip_buffer.getvalue(), "final_selected_pdfs.zip", "application/zip"



def _tab_title(label: str, frame: pd.DataFrame) -> str:
    return f"{label} ({len(frame)})"



def _render_final_queue(queue_frame: pd.DataFrame, user: dict, faculty: str, key_prefix: str):
    display = queue_frame[
        [
            "final_id",
            "request_id",
            "student_name",
            "prn",
            "seat_no",
            "session_name",
            "exam_name",
            "program_code",
            "final_status",
            "action_date",
        ]
    ].copy()
    display["final_status"] = display["final_status"].map(lambda value: FINAL_LABELS.get(value, value))
    detailed_export = build_request_export_df(queue_frame, request_status_labels={"ADMIN_APPROVED": "Approved"}, final_status_labels=FINAL_LABELS)

    st.subheader("Selectable Queue")
    if display.empty:
        st.info("No records are available in this tab.")
        selected_rows = display
    else:
        selected_rows = selectable_editor(display, f"{key_prefix}_selection_editor", label="Pick")
    selected_ids = selected_rows["final_id"].astype(int).tolist() if not selected_rows.empty else []

    export_cols = st.columns(2)
    export_cols[0].download_button(
        "Download filtered CSV",
        csv_bytes(display),
        "final_filtered.csv",
        "text/csv",
        key=f"{key_prefix}_download_csv",
    )
    export_cols[1].download_button(
        "Download filtered Excel",
        excel_bytes(detailed_export),
        "final_filtered.xlsx",
        key=f"{key_prefix}_download_excel",
    )

    if not selected_ids:
        st.info("Select one or more IDs from the queue to enable downloads and bulk actions.")
        return

    selected_export = display[display["final_id"].isin(selected_ids)].copy()
    selected_detailed_export = build_request_export_df(
        queue_frame[queue_frame["final_id"].isin(selected_ids)],
        request_status_labels={"ADMIN_APPROVED": "Approved"},
        final_status_labels=FINAL_LABELS,
    )
    selected_download_cols = st.columns(2)
    selected_download_cols[0].download_button(
        "Download selected CSV",
        csv_bytes(selected_export),
        "final_selected.csv",
        "text/csv",
        key=f"{key_prefix}_download_selected_csv",
    )
    selected_download_cols[1].download_button(
        "Download selected Excel",
        excel_bytes(selected_detailed_export),
        "final_selected.xlsx",
        key=f"{key_prefix}_download_selected_excel",
    )

    def update_status(new_status: str):
        with get_conn() as conn:
            conn.executemany(
                "UPDATE final_actions SET final_status=?, updated_by=?, updated_at=CURRENT_TIMESTAMP WHERE id=?",
                [(new_status, user["id"], final_id) for final_id in selected_ids],
            )
        dump_db()
        log_action(
            user["username"],
            f"FINAL_{new_status}_BULK",
            "final_actions",
            ",".join(map(str, selected_ids)),
            {"faculty": faculty},
        )
        st.success(f"Updated {len(selected_ids)} item(s) to {FINAL_LABELS.get(new_status, new_status)}.")
        st.rerun()

    action_cols = st.columns(3)
    if action_cols[0].button("Mark selected as done", type="primary", key=f"{key_prefix}_mark_done"):
        update_status("DONE")
    if action_cols[1].button("Move selected back to pending", key=f"{key_prefix}_mark_pending"):
        update_status("PENDING")
    if action_cols[2].button("Raise query on selected", key=f"{key_prefix}_mark_query"):
        update_status("QUERY")

    detail_row = queue_frame[queue_frame["final_id"] == selected_ids[0]].iloc[0].to_dict()
    st.markdown("**Selected Record Details**")
    st.write(f"Remark: {detail_row.get('remark') or '-'}")
    st.write(f"Result Status: {detail_row.get('result_status') or '-'}")
    st.write(f"Clerk Comment: {detail_row.get('clerk_comment') or '-'}")
    st.write(f"Admin Comment: {detail_row.get('admin_comment') or '-'}")
    st.write(f"RD: {detail_row.get('rd') or '-'} | AD: {detail_row.get('ad') or '-'} | MEMO: {detail_row.get('memo') or '-'}")
    render_marksheet_sections(detail_row, heading_prefix="Imported")

    selected_files = _existing_pdf_paths(queue_frame[queue_frame["final_id"].isin(selected_ids)])
    if selected_files:
        data, file_name, mime = _pdf_payload(selected_files)
        st.download_button(
            "Download selected PDF" if len(selected_files) == 1 else "Download selected PDFs (ZIP)",
            data,
            file_name,
            mime,
            key=f"{key_prefix}_download_selected_pdf",
        )
    else:
        st.caption("No generated PDF is attached to the selected rows.")



def render(user):
    faculty = require_faculty(user)
    page_header(
        "Final Generator Queue",
        "Process approved records and download generated letters for your faculty.",
        badge=faculty or "Faculty not assigned",
    )
    if not faculty:
        return

    queue = df_query(
        f"""
        SELECT
            fa.id AS final_id,
            fa.final_status,
            fa.updated_at AS action_date,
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
            l.file_path
        FROM final_actions fa
        JOIN edit_requests er ON er.id = fa.request_id
        JOIN students s ON s.id = er.student_id
        JOIN sessions se ON se.id = s.session_id
        JOIN exams e ON e.id = s.exam_id
        LEFT JOIN letters l ON l.request_id = er.id
        WHERE er.status = 'ADMIN_APPROVED'
          AND {faculty_match('er.faculty')}
          AND {faculty_match('s.faculty')}
          AND {faculty_match('e.faculty')}
        ORDER BY fa.id DESC
        """,
        (faculty, faculty, faculty),
    )

    if queue.empty:
        st.info("No approved items are available for this faculty yet.")
        return

    action_cols = st.columns([1, 3])
    if action_cols[0].button("Reset filters", key="final_reset_filters"):
        _reset_final_filters()
        st.rerun()
    action_cols[1].caption("Course/date filters stay global, while the tabs split the queue by status.")

    filter_cols = st.columns(2)
    selected_exam = filter_cols[0].selectbox(
        "Course",
        [ALL_COURSES] + sorted(queue["exam_name"].unique().tolist()),
        key="final_exam_filter",
    )
    selected_date = filter_cols[1].selectbox(
        "Action date",
        [ALL_DATES] + _available_dates(queue["action_date"]),
        key="final_date_filter",
    )

    filtered = queue.copy()
    if selected_exam != ALL_COURSES:
        filtered = filtered[filtered["exam_name"] == selected_exam]
    if selected_date != ALL_DATES:
        action_dates = pd.to_datetime(filtered["action_date"], errors="coerce").dt.strftime("%Y-%m-%d")
        filtered = filtered[action_dates == selected_date]

    st.caption(f"Showing {len(filtered)} of {len(queue)} approved items for {faculty}.")
    if filtered.empty:
        st.info("No records match the current course/date filters.")
        return

    tab_frames = [(label, filtered[filtered["final_status"].isin(statuses)].copy()) for label, statuses in FINAL_TAB_SPECS]
    tabs = st.tabs([_tab_title(label, frame) for label, frame in tab_frames])
    for tab, (label, frame) in zip(tabs, tab_frames):
        with tab:
            if label == "Rejected":
                st.caption("This tab shows records where a final-stage query was raised.")
            _render_final_queue(frame, user, faculty, f"final_{label.lower()}")

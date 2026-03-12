import json
import re
from datetime import datetime

import pandas as pd
import streamlit as st


CORE_IMPORT_COLUMNS = {
    "name",
    "prn",
    "seat_no",
    "sex",
    "sem1_gpi",
    "sem2_gpi",
    "sem3_gpi",
    "sem4_gpi",
    "sem5_gpi",
    "sem6_gpi",
    "cgpi",
    "gcgpi",
    "remark",
    "result_status",
}

DISPLAY_TO_DB = {
    "NAME": "name",
    "PRN": "prn",
    "SEAT_NO": "seat_no",
    "SEX": "sex",
    "SGP1": "sem1_gpi",
    "SGP2": "sem2_gpi",
    "SGP3": "sem3_gpi",
    "SGP4": "sem4_gpi",
    "SGP5": "sem5_gpi",
    "SGP6": "sem6_gpi",
    "CGPA": "cgpi",
    "GCGPA": "gcgpi",
    "RSLT": "result_status",
    "REMARK": "remark",
}
DB_TO_DISPLAY = {value: key for key, value in DISPLAY_TO_DB.items()}
NUMERIC_DB_FIELDS = {"sem1_gpi", "sem2_gpi", "sem3_gpi", "sem4_gpi", "sem5_gpi", "sem6_gpi", "cgpi", "gcgpi"}
READ_ONLY_DISPLAY_COLUMNS = {"ID", "CGPA", "REMARK"}
BASE_DISPLAY_ORDER = [
    "ID",
    "NAME",
    "PRN",
    "SEAT_NO",
    "SEX",
    "SGP1",
    "SGP2",
    "SGP3",
    "SGP4",
    "SGP5",
    "SGP6",
    "CGPA",
    "GCGPA",
    "RSLT",
    "RES",
    "REMARK",
]

SUBJECT_FIELD_LABELS = {
    "CD": "Code",
    "T": "Theory",
    "T_RM": "Theory Remark",
    "T_EX": "Theory Exemption",
    "T_FLG": "Theory Flag",
    "T_224": "Theory 224",
    "T_42": "Theory 42",
    "T_45": "Theory 45",
    "T_229": "Theory 229",
    "I": "Internal",
    "I_FLG": "Internal Flag",
    "I_RM": "Internal Remark",
    "I_224": "Internal 224",
    "I_42": "Internal 42",
    "I_45": "Internal 45",
    "I_229": "Internal 229",
}

GRADE_FIELD_LABELS = {
    "GR": "Grade",
    "GP": "Grade Points",
    "CR": "Credits",
}

SUBJECT_PATTERN = re.compile(r"^P(\d+)_(.+)$", re.IGNORECASE)
GRADE_PATTERN = re.compile(r"^(GR|GP|CR)(\d+)$", re.IGNORECASE)
SGPI_PATTERN = re.compile(r"^SGP\d+$", re.IGNORECASE)


def _is_missing(value) -> bool:
    if value is None:
        return True
    try:
        if pd.isna(value):
            return True
    except Exception:
        pass
    return str(value).strip() == ""


def normalize_value(value):
    if _is_missing(value):
        return ""
    if isinstance(value, float):
        if value.is_integer():
            return str(int(value))
        return f"{value:.2f}".rstrip("0").rstrip(".")
    return str(value).strip()


def _safe_float(value):
    normalized = normalize_value(value)
    if normalized == "":
        return None
    try:
        return float(normalized)
    except Exception:
        return None


def _payload_sort_key(key: str):
    key_upper = key.upper()
    subject_match = SUBJECT_PATTERN.match(key_upper)
    if subject_match:
        return (0, int(subject_match.group(1)), subject_match.group(2))
    grade_match = GRADE_PATTERN.match(key_upper)
    if grade_match:
        return (1, int(grade_match.group(2)), grade_match.group(1))
    sgpi_match = SGPI_PATTERN.match(key_upper)
    if sgpi_match:
        return (2, int(key_upper.replace("SGP", "")), "")
    return (3, key_upper)


def build_marks_payload(row) -> str | None:
    payload = {}
    for column, value in row.items():
        column_name = str(column).strip()
        if not column_name or column_name in CORE_IMPORT_COLUMNS:
            continue
        normalized = normalize_value(value)
        if normalized:
            payload[column_name.upper()] = normalized
    return json.dumps(payload, ensure_ascii=True) if payload else None


def parse_marks_payload(value) -> dict:
    if not value:
        return {}
    if isinstance(value, dict):
        return value
    try:
        loaded = json.loads(value)
    except Exception:
        return {}
    return loaded if isinstance(loaded, dict) else {}


def flatten_student_record(student: dict) -> dict:
    flat = {"ID": student.get("id", "")}
    for db_field, display_label in DB_TO_DISPLAY.items():
        flat[display_label] = normalize_value(student.get(db_field))
    payload = parse_marks_payload(student.get("marks_payload"))
    for key in sorted(payload.keys(), key=_payload_sort_key):
        key_upper = key.upper()
        if key_upper not in flat:
            flat[key_upper] = normalize_value(payload[key])
    return flat


def flatten_students_df(students: pd.DataFrame) -> pd.DataFrame:
    if students.empty:
        return students
    rows = [flatten_student_record(row.to_dict()) for _, row in students.iterrows()]
    flat = pd.DataFrame(rows).fillna("")
    ordered = [column for column in BASE_DISPLAY_ORDER if column in flat.columns]
    remaining = sorted([column for column in flat.columns if column not in ordered], key=_payload_sort_key)
    return flat[ordered + remaining]


def compute_auto_cgpa(flat_row: dict, fallback=None):
    sgpis = [_safe_float(flat_row.get(f"SGP{index}")) for index in range(1, 7)]
    if all(value is not None for value in sgpis):
        return round(sum(sgpis) / len(sgpis), 2)
    return _safe_float(fallback)


def _field_label_for_summary(field_name: str) -> str:
    key = field_name.upper()
    if key.startswith("SGP") and key[3:].isdigit():
        return f"SGPI {key[3:]}"
    if key in {"CGPA", "GCGPA", "RSLT", "RES", "SEX", "PRN", "SEAT_NO", "NAME"}:
        return key
    subject_match = SUBJECT_PATTERN.match(key)
    if subject_match:
        subject_number = subject_match.group(1)
        suffix = subject_match.group(2)
        return f"P{subject_number} {suffix}"
    return key.replace("_", " ")


def _describe_change(field_name: str, old_value: str, new_value: str) -> str:
    label = _field_label_for_summary(field_name)
    if field_name.upper() == "RES":
        old_res = old_value.upper()
        new_res = new_value.upper()
        if old_value == "" and new_value != "":
            return f"{new_res} added"
        if old_value != "" and new_value == "":
            return f"{old_res} removed"
        return f"changed {label} from {old_res} to {new_res}"
    if old_value == "" and new_value != "":
        return f"added {label} {new_value}"
    if old_value != "" and new_value == "":
        return f"removed {label} {old_value}"
    return f"changed {label} from {old_value} to {new_value}"


def _all_sgpis_present(flat_row: dict) -> bool:
    return all(normalize_value(flat_row.get(f"SGP{index}")) for index in range(1, 7))


def _sgpi_added_indexes(original_flat: dict, edited_flat: dict) -> list[int]:
    return [
        index
        for index in range(1, 7)
        if normalize_value(original_flat.get(f"SGP{index}")) == "" and normalize_value(edited_flat.get(f"SGP{index}")) != ""
    ]


def _timestamp_text(moment: datetime | None = None) -> str:
    value = moment or datetime.now()
    return value.strftime("%Y-%m-%d %H:%M:%S")


def _auto_clear_rle_res(original_flat: dict, edited_flat: dict):
    if normalize_value(original_flat.get("RES")).upper() == "RLE" and _all_sgpis_present(edited_flat):
        edited_flat["RES"] = ""


def _build_removed_summary(
    removed_label: str,
    original_flat: dict,
    edited_flat: dict,
    removed_at: datetime,
    lead_parts: list[str] | None = None,
    skip_fields: set[str] | None = None,
) -> str:
    compare_fields = set(original_flat) | set(edited_flat)
    compare_fields.discard("ID")
    compare_fields.discard("REMARK")
    ignored_fields = {"RES"} | (skip_fields or set())

    extra_changes = []
    for field_name in sorted(compare_fields, key=_payload_sort_key):
        if field_name in ignored_fields:
            continue
        old_value = normalize_value(original_flat.get(field_name))
        new_value = normalize_value(edited_flat.get(field_name))
        if old_value == new_value:
            continue
        extra_changes.append(_describe_change(field_name, old_value, new_value))

    summary_parts = lead_parts[:] if lead_parts else []
    if not summary_parts:
        summary_parts.append(f"{removed_label} removed on {_timestamp_text(removed_at)}")
    summary = " + ".join(summary_parts)
    if extra_changes:
        summary = summary + "; " + "; ".join(extra_changes)
    return summary if len(summary) <= 500 else summary[:497] + "..."


def _rle_removed_summary(original_flat: dict, edited_flat: dict, removed_at: datetime) -> str | None:
    if normalize_value(original_flat.get("RES")).upper() != "RLE":
        return None
    if normalize_value(edited_flat.get("RES")) != "":
        return None

    sgpi_added = _sgpi_added_indexes(original_flat, edited_flat)
    lead_parts = [f"RLE removed on {_timestamp_text(removed_at)}"]
    if _all_sgpis_present(edited_flat) and sgpi_added:
        lead_parts.append(f"SGPI ({', '.join(str(index) for index in sgpi_added)}) added")

    skip_fields = {"CGPA"} | {f"SGP{index}" for index in sgpi_added}
    return _build_removed_summary("RLE", original_flat, edited_flat, removed_at, lead_parts=lead_parts, skip_fields=skip_fields)


def _rpv_removed_summary(original_flat: dict, edited_flat: dict, removed_at: datetime) -> str | None:
    if normalize_value(original_flat.get("RES")).upper() != "RPV":
        return None
    if normalize_value(edited_flat.get("RES")) != "":
        return None
    return _build_removed_summary("RPV", original_flat, edited_flat, removed_at)


def build_change_summary(original_flat: dict, edited_flat: dict, removed_at: datetime | None = None) -> str:
    removed_at = removed_at or datetime.now()

    rle_removed_summary = _rle_removed_summary(original_flat, edited_flat, removed_at)
    if rle_removed_summary:
        return rle_removed_summary

    rpv_removed_summary = _rpv_removed_summary(original_flat, edited_flat, removed_at)
    if rpv_removed_summary:
        return rpv_removed_summary

    compare_fields = set(original_flat) | set(edited_flat)
    compare_fields.discard("ID")
    compare_fields.discard("REMARK")
    changes = []
    for field_name in sorted(compare_fields, key=_payload_sort_key):
        old_value = normalize_value(original_flat.get(field_name))
        new_value = normalize_value(edited_flat.get(field_name))
        if old_value == new_value:
            continue
        changes.append(_describe_change(field_name, old_value, new_value))
    if not changes:
        return "No field changes captured"
    summary = "; ".join(changes)
    return summary if len(summary) <= 500 else summary[:497] + "..."


def build_student_update(student: dict, edited_flat: dict) -> dict:
    flat_copy = {key: normalize_value(value) for key, value in edited_flat.items()}
    original_flat = flatten_student_record(student)
    _auto_clear_rle_res(original_flat, flat_copy)
    computed_cgpa = compute_auto_cgpa(flat_copy, fallback=student.get("cgpi"))
    flat_copy["CGPA"] = normalize_value(computed_cgpa)
    removed_at = datetime.now()
    remark_summary = build_change_summary(original_flat, flat_copy, removed_at=removed_at)
    flat_copy["REMARK"] = remark_summary

    core_updates = {}
    for display_label, db_field in DISPLAY_TO_DB.items():
        if display_label == "REMARK":
            continue
        raw_value = flat_copy.get(display_label)
        if db_field in NUMERIC_DB_FIELDS:
            core_updates[db_field] = _safe_float(raw_value)
        else:
            normalized = normalize_value(raw_value)
            core_updates[db_field] = normalized or None
    core_updates["cgpi"] = computed_cgpa
    core_updates["remark"] = remark_summary

    payload = {}
    for key, value in flat_copy.items():
        key_upper = key.upper()
        if key_upper in READ_ONLY_DISPLAY_COLUMNS or key_upper in DISPLAY_TO_DB:
            continue
        normalized = normalize_value(value)
        if normalized:
            payload[key_upper] = normalized

    return {
        "core_updates": core_updates,
        "marks_payload": json.dumps(payload, ensure_ascii=True) if payload else None,
        "preview_row": flat_copy,
        "remark_summary": remark_summary,
        "cgpa": computed_cgpa,
    }


def build_request_export_df(
    frame: pd.DataFrame,
    request_status_labels: dict | None = None,
    final_status_labels: dict | None = None,
) -> pd.DataFrame:
    if frame.empty:
        return frame.copy()

    rows = []
    for _, row in frame.iterrows():
        data = row.to_dict()
        student_record = {
            "id": data.get("student_id"),
            "name": data.get("student_name") or data.get("name"),
            "prn": data.get("prn"),
            "seat_no": data.get("seat_no"),
            "sex": data.get("sex"),
            "sem1_gpi": data.get("sem1_gpi"),
            "sem2_gpi": data.get("sem2_gpi"),
            "sem3_gpi": data.get("sem3_gpi"),
            "sem4_gpi": data.get("sem4_gpi"),
            "sem5_gpi": data.get("sem5_gpi"),
            "sem6_gpi": data.get("sem6_gpi"),
            "cgpi": data.get("cgpi"),
            "gcgpi": data.get("gcgpi"),
            "remark": data.get("remark"),
            "result_status": data.get("result_status"),
            "marks_payload": data.get("marks_payload"),
        }
        flattened = flatten_student_record(student_record)

        export_row = {
            "REQUEST_ID": normalize_value(data.get("request_id")),
            "REQUEST_STATUS": request_status_labels.get(data.get("status"), data.get("status")) if request_status_labels else normalize_value(data.get("status")),
            "FINAL_ID": normalize_value(data.get("final_id")),
            "FINAL_STATUS": final_status_labels.get(data.get("final_status"), data.get("final_status")) if final_status_labels else normalize_value(data.get("final_status")),
            "SESSION_NAME": normalize_value(data.get("session_name")),
            "EXAM_NAME": normalize_value(data.get("exam_name")),
            "PROGRAM_CODE": normalize_value(data.get("program_code")),
            "RD": normalize_value(data.get("rd")),
            "AD": normalize_value(data.get("ad")),
            "MEMO": normalize_value(data.get("memo")),
            "CLERK_COMMENT": normalize_value(data.get("clerk_comment")),
            "ADMIN_COMMENT": normalize_value(data.get("admin_comment")),
            "WHAT_CHANGED": normalize_value(data.get("remark")),
            "REQUEST_CREATED_AT": normalize_value(data.get("created_at")),
            "REQUEST_UPDATED_AT": normalize_value(data.get("updated_at")),
            "ACTION_DATE": normalize_value(data.get("action_date")),
            "LETTER_FILE": normalize_value(data.get("file_path")),
        }
        export_row.update(flattened)
        rows.append(export_row)

    return pd.DataFrame(rows).fillna("")


def academic_metrics_df(student: dict) -> pd.DataFrame:
    rows = []
    for field, label in [
        ("sem1_gpi", "SGPI 1"),
        ("sem2_gpi", "SGPI 2"),
        ("sem3_gpi", "SGPI 3"),
        ("sem4_gpi", "SGPI 4"),
        ("sem5_gpi", "SGPI 5"),
        ("sem6_gpi", "SGPI 6"),
        ("cgpi", "CGPI"),
        ("gcgpi", "GCGPI"),
    ]:
        normalized = normalize_value(student.get(field))
        if normalized:
            rows.append({"Metric": label, "Value": normalized})
    return pd.DataFrame(rows)


def subject_marks_df(payload_value) -> pd.DataFrame:
    payload = parse_marks_payload(payload_value)
    subject_rows = {}

    for key, value in payload.items():
        key_upper = key.upper()
        subject_match = SUBJECT_PATTERN.match(key_upper)
        if subject_match:
            subject_number = int(subject_match.group(1))
            subject_field = subject_match.group(2)
            row = subject_rows.setdefault(subject_number, {"Subject": f"Subject {subject_number}"})
            row[SUBJECT_FIELD_LABELS.get(subject_field, subject_field.replace("_", " ").title())] = value
            continue

        grade_match = GRADE_PATTERN.match(key_upper)
        if grade_match:
            grade_key = grade_match.group(1).upper()
            subject_number = int(grade_match.group(2))
            row = subject_rows.setdefault(subject_number, {"Subject": f"Subject {subject_number}"})
            row[GRADE_FIELD_LABELS[grade_key]] = value

    if not subject_rows:
        return pd.DataFrame()

    ordered_columns = [
        "Subject",
        "Code",
        "Theory",
        "Theory Remark",
        "Theory Exemption",
        "Theory Flag",
        "Theory 224",
        "Theory 42",
        "Theory 45",
        "Theory 229",
        "Internal",
        "Internal Flag",
        "Internal Remark",
        "Internal 224",
        "Internal 42",
        "Internal 45",
        "Internal 229",
        "Grade",
        "Grade Points",
        "Credits",
    ]
    marks = pd.DataFrame([subject_rows[index] for index in sorted(subject_rows)]).fillna("")
    ordered = [column for column in ordered_columns if column in marks.columns]
    remaining = [column for column in marks.columns if column not in ordered]
    return marks[ordered + remaining]


def additional_fields_df(payload_value) -> pd.DataFrame:
    payload = parse_marks_payload(payload_value)
    rows = []
    for key, value in payload.items():
        key_upper = key.upper()
        if SUBJECT_PATTERN.match(key_upper) or GRADE_PATTERN.match(key_upper) or SGPI_PATTERN.match(key_upper):
            continue
        rows.append({"Field": key_upper.replace("_", " ").title(), "Value": value})
    return pd.DataFrame(rows)


def render_marksheet_sections(student: dict, heading_prefix: str = ""):
    prefix = f"{heading_prefix.strip()} " if heading_prefix else ""
    metrics = academic_metrics_df(student)
    if not metrics.empty:
        st.markdown(f"**{prefix}Academic Metrics**")
        st.dataframe(metrics, use_container_width=True, hide_index=True)

    subject_marks = subject_marks_df(student.get("marks_payload"))
    if not subject_marks.empty:
        st.markdown(f"**{prefix}Subject Marks**")
        st.dataframe(subject_marks, use_container_width=True, hide_index=True)

    additional_fields = additional_fields_df(student.get("marks_payload"))
    if not additional_fields.empty:
        with st.expander(f"{prefix}Additional Imported Fields", expanded=False):
            st.dataframe(additional_fields, use_container_width=True, hide_index=True)

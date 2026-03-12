import sqlite3
from pdf_gen import generate_letter

conn = sqlite3.connect('rle_runtime.db')
conn.row_factory = sqlite3.Row
row = conn.execute(
    """
    SELECT
        er.id AS request_id,
        er.status,
        er.created_at,
        er.updated_at,
        er.clerk_comment,
        er.admin_comment,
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
        e.faculty AS exam_faculty
    FROM edit_requests er
    JOIN students s ON s.id = er.student_id
    JOIN sessions se ON se.id = s.session_id
    JOIN exams e ON e.id = s.exam_id
    WHERE er.id = 1
    """
).fetchone()
print(generate_letter(dict(row)))

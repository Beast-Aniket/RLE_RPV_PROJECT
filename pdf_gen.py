import re
from datetime import datetime
from pathlib import Path
from xml.sax.saxutils import escape

from reportlab.lib import colors
from reportlab.lib.enums import TA_JUSTIFY, TA_LEFT, TA_RIGHT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.pdfbase.pdfmetrics import stringWidth
from reportlab.pdfgen.canvas import Canvas
from reportlab.platypus import Paragraph, Table, TableStyle

from marks_utils import normalize_value, parse_marks_payload
from pdf_config import PDF_SETTINGS

OUT_DIR = Path("letters")
OUT_DIR.mkdir(exist_ok=True)

PAGE_WIDTH, PAGE_HEIGHT = A4
LEFT_MARGIN = 20 * mm
RIGHT_MARGIN = 20 * mm
CONTENT_WIDTH = PAGE_WIDTH - LEFT_MARGIN - RIGHT_MARGIN
LOGO_SIZE = 22 * mm

BODY_STYLE = ParagraphStyle(
    "LetterBody",
    fontName="Times-Roman",
    fontSize=11,
    leading=14.5,
    alignment=TA_JUSTIFY,
    firstLineIndent=18,
)

FOOTER_STYLE = ParagraphStyle(
    "LetterFooter",
    fontName="Times-Roman",
    fontSize=11,
    leading=14,
    alignment=TA_LEFT,
)

COPY_STYLE = ParagraphStyle(
    "LetterCopy",
    fontName="Times-Roman",
    fontSize=10.5,
    leading=13.2,
    alignment=TA_LEFT,
)

SIGN_STYLE = ParagraphStyle(
    "LetterSign",
    fontName="Times-Roman",
    fontSize=11,
    leading=14,
    alignment=TA_RIGHT,
)


def _safe(value, default: str = "") -> str:
    normalized = normalize_value(value)
    return normalized if normalized else default



def _pick_first(*values, default: str = "") -> str:
    for value in values:
        normalized = normalize_value(value)
        if normalized:
            return normalized
    return default



def _pick_decimal(*values, default: str = "") -> str:
    for value in values:
        normalized = normalize_value(value)
        if not normalized:
            continue
        try:
            return f"{float(normalized):.2f}"
        except Exception:
            return normalized
    return default



def _issue_type(request_row: dict, payload: dict) -> str:
    for value in [payload.get("RES"), request_row.get("remark"), request_row.get("result_status")]:
        text = normalize_value(value).upper()
        if "RPV" in text:
            return "RPV"
        if "RLE" in text:
            return "RLE"
    return "RLE"



def _format_exam_session(value) -> str:
    session = normalize_value(value)
    if not session:
        return PDF_SETTINGS["exam_session_fallback"]
    match = re.fullmatch(r"([A-Za-z]+)\s+(\d{4})", session.replace(",", " ").strip())
    if match:
        return f"{match.group(1).title()}, {match.group(2)}"
    return session.title()



def _course_name(request_row: dict) -> str:
    return _pick_first(request_row.get("exam_name"), default=PDF_SETTINGS["course_name_fallback"])



def _student_name(request_row: dict, payload: dict) -> str:
    name = _pick_first(request_row.get("student_name"), payload.get("NAME"), default="Student Name")
    return name.title() if name == name.upper() else name



def _honorific(request_row: dict, payload: dict) -> str:
    sex = _pick_first(request_row.get("sex"), payload.get("SEX"), default="").upper()
    if sex in {"F", "FEMALE"}:
        return "Kum."
    if sex in {"M", "MALE"}:
        return "Shri."
    return "Shri/Kum."



def _college_code(payload: dict) -> str:
    return _pick_first(payload.get("COLL_NO"), default="____")



def _college_name(payload: dict) -> str:
    college_no = _college_code(payload)
    return _pick_first(
        payload.get("COLLEGE_NAME"),
        payload.get("COLL_NAME"),
        payload.get("COLLEGE"),
        default=PDF_SETTINGS["college_name_template"].format(college_no=college_no),
    )



def _college_address_lines(payload: dict) -> tuple[str, str]:
    defaults = PDF_SETTINGS["college_address_lines"]
    line1 = _pick_first(
        payload.get("COLLEGE_ADDRESS1"),
        payload.get("COLL_ADDR1"),
        payload.get("ADDRESS1"),
        payload.get("COLLEGE_ADDRESS"),
        default=defaults[0],
    )
    line2 = _pick_first(
        payload.get("COLLEGE_ADDRESS2"),
        payload.get("COLL_ADDR2"),
        payload.get("ADDRESS2"),
        default=defaults[1],
    )
    return line1, line2



def _subject_line(request_row: dict, payload: dict) -> tuple[str, str]:
    seat_no = _pick_first(request_row.get("seat_no"), payload.get("SEAT_NO"), default="____")
    course_name = _course_name(request_row)
    exam_session = _format_exam_session(request_row.get("session_name"))
    return f"(Candidate Seat No. {seat_no} {course_name}", f"Examination {exam_session})"



def _body_text(request_row: dict, payload: dict, issue_type: str) -> str:
    template = PDF_SETTINGS["body_templates"][issue_type]
    return template.format(
        course_name=_course_name(request_row),
        exam_session=_format_exam_session(request_row.get("session_name")),
        cgpi=_pick_decimal(request_row.get("cgpi"), payload.get("CGPA"), default="____"),
    )



def _sgpi_values(request_row: dict, payload: dict) -> list[str]:
    values = []
    for index in range(1, 6):
        values.append(_pick_decimal(request_row.get(f"sem{index}_gpi"), payload.get(f"SGP{index}"), default="-"))
    return values



def _paragraph_text(text: str) -> str:
    return escape(text).replace("\n", "<br/>")



def _draw_paragraph(canvas: Canvas, text: str, style: ParagraphStyle, x: float, y_top: float, width: float) -> float:
    paragraph = Paragraph(_paragraph_text(text), style)
    _, height = paragraph.wrap(width, PAGE_HEIGHT)
    paragraph.drawOn(canvas, x, y_top - height)
    return y_top - height



def _draw_logo(canvas: Canvas):
    logo_path = Path(PDF_SETTINGS["logo_path"])
    if logo_path.exists():
        x = (PAGE_WIDTH - LOGO_SIZE) / 2.0
        y = PAGE_HEIGHT - (43 * mm)
        canvas.drawImage(str(logo_path), x, y, width=LOGO_SIZE, height=LOGO_SIZE, preserveAspectRatio=True, mask="auto")



def _draw_underlined_center_line(canvas: Canvas, text: str, y: float, max_width: float) -> float:
    font_name = "Times-Bold"
    font_size = 11.0
    while font_size > 8.5 and stringWidth(text, font_name, font_size) > max_width:
        font_size -= 0.5
    canvas.setFont(font_name, font_size)
    canvas.drawCentredString(PAGE_WIDTH / 2.0, y, text)
    text_width = stringWidth(text, font_name, font_size)
    left_x = (PAGE_WIDTH - text_width) / 2.0
    canvas.line(left_x, y - 2, left_x + text_width, y - 2)
    return y - font_size - 7



def _draw_office_block(canvas: Canvas, current_date: datetime):
    x = PAGE_WIDTH - RIGHT_MARGIN - (48 * mm)
    y = PAGE_HEIGHT - (24 * mm)
    canvas.setFont("Times-Roman", 11)
    for line in PDF_SETTINGS["office_lines"]:
        canvas.drawString(x, y, line)
        y -= 14
    canvas.drawString(x, y - 4, PDF_SETTINGS["office_reference_template"].format(year=current_date.strftime("%Y")))
    canvas.drawString(x, y - 18, PDF_SETTINGS["office_date_template"].format(date=current_date.strftime("%d / %m / %Y")))



def _draw_address_block(canvas: Canvas, request_row: dict, payload: dict):
    x = LEFT_MARGIN
    y = PAGE_HEIGHT - (75 * mm)
    line1, line2 = _college_address_lines(payload)
    lines = [
        f"{_honorific(request_row, payload)} {_student_name(request_row, payload)}",
        "C/o The Principal,",
        _college_name(payload),
        line1,
        line2,
    ]
    canvas.setFont("Times-Roman", 11)
    for line in lines:
        canvas.drawString(x, y, line)
        y -= 14
    return y



def _draw_subject_block(canvas: Canvas, request_row: dict, payload: dict, y_top: float) -> float:
    line1, line2 = _subject_line(request_row, payload)
    y = _draw_underlined_center_line(canvas, line1, y_top, CONTENT_WIDTH)
    return _draw_underlined_center_line(canvas, line2, y + 2, CONTENT_WIDTH)



def _draw_rle_table(canvas: Canvas, y_top: float, values: list[str]) -> float:
    table = Table(
        [["Sem.", "I", "II", "III", "IV", "V"], ["GPA", *values]],
        colWidths=[18 * mm, 18 * mm, 18 * mm, 18 * mm, 18 * mm, 18 * mm],
        rowHeights=[8 * mm, 8 * mm],
    )
    table.setStyle(
        TableStyle(
            [
                ("GRID", (0, 0), (-1, -1), 0.8, colors.black),
                ("FONTNAME", (0, 0), (-1, -1), "Times-Roman"),
                ("FONTSIZE", (0, 0), (-1, -1), 10.5),
                ("ALIGN", (0, 0), (-1, -1), "CENTER"),
                ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
            ]
        )
    )
    width, height = table.wrap(0, 0)
    x = (PAGE_WIDTH - width) / 2.0
    table.drawOn(canvas, x, y_top - height)
    return y_top - height



def _draw_signoff(canvas: Canvas, y_top: float):
    sign_text = f"Yours faithfully,\n\n\nSd/-\n{PDF_SETTINGS['signatory']}"
    return _draw_paragraph(canvas, sign_text, SIGN_STYLE, PAGE_WIDTH - RIGHT_MARGIN - (65 * mm), y_top, 65 * mm)



def _draw_bottom_section(canvas: Canvas, payload: dict, current_date: datetime, y_top: float):
    divider_y = y_top - 8
    canvas.line(LEFT_MARGIN - 2, divider_y, PAGE_WIDTH - RIGHT_MARGIN + 2, divider_y)

    text_y = divider_y - 18
    canvas.setFont("Times-Roman", 11)
    canvas.drawString(LEFT_MARGIN, text_y, PDF_SETTINGS["bottom_reference_template"].format(year=current_date.strftime("%Y")))
    canvas.drawCentredString(PAGE_WIDTH / 2.0, text_y, PDF_SETTINGS["bottom_city"])
    canvas.drawRightString(PAGE_WIDTH - RIGHT_MARGIN, text_y, PDF_SETTINGS["bottom_date_template"].format(date=current_date.strftime("%d %B, %Y")))

    y = text_y - 20
    canvas.drawString(LEFT_MARGIN, y, "Copy forwarded with compliments for information to:-")
    y -= 14

    address1, address2 = _college_address_lines(payload)
    copy_lines = [
        "1. The Principal,",
        f"   {_college_name(payload)}",
        f"   {address1}",
        f"   {address2}",
        "",
        "2. The Director, C.C. F. for information and necessary action.",
        "",
        "3. " + PDF_SETTINGS["copy_note_template"].format(amended_date=current_date.strftime("%d-%b-%Y")),
    ]
    y = _draw_paragraph(canvas, "\n".join(copy_lines), COPY_STYLE, LEFT_MARGIN, y, CONTENT_WIDTH)
    _draw_paragraph(canvas, f"\n\nSd/-\n{PDF_SETTINGS['signatory']}", SIGN_STYLE, PAGE_WIDTH - RIGHT_MARGIN - (65 * mm), y - 10, 65 * mm)



def generate_letter(request_row: dict) -> str:
    payload = parse_marks_payload(request_row.get("marks_payload"))
    issue_type = _issue_type(request_row, payload)
    file_path = OUT_DIR / f"request_{request_row['request_id']}_{issue_type.lower()}.pdf"
    current_date = datetime.now()

    canvas = Canvas(str(file_path), pagesize=A4)
    canvas.setTitle(file_path.stem.replace("_", " "))
    canvas.setStrokeColor(colors.black)
    canvas.setFillColor(colors.black)

    canvas.setFont("Times-Bold", 22)
    canvas.drawCentredString(PAGE_WIDTH / 2.0, PAGE_HEIGHT - (18 * mm), PDF_SETTINGS["university_title"])

    _draw_logo(canvas)
    _draw_office_block(canvas, current_date)
    address_bottom = _draw_address_block(canvas, request_row, payload)

    y = _draw_subject_block(canvas, request_row, payload, address_bottom - 12)
    canvas.setFont("Times-Roman", 11)
    canvas.drawString(LEFT_MARGIN, y - 12, PDF_SETTINGS["salutation"])
    y -= 26

    y = _draw_paragraph(canvas, _body_text(request_row, payload, issue_type), BODY_STYLE, LEFT_MARGIN, y, CONTENT_WIDTH)
    y -= 10

    if issue_type == "RLE":
        y = _draw_rle_table(canvas, y, _sgpi_values(request_row, payload))
        y -= 14

    y = _draw_paragraph(canvas, PDF_SETTINGS["collection_text"], FOOTER_STYLE, LEFT_MARGIN, y, CONTENT_WIDTH)
    y -= 4
    y = _draw_signoff(canvas, y)
    _draw_bottom_section(canvas, payload, current_date, y)

    canvas.save()
    return str(file_path)

from dataclasses import dataclass
from pathlib import Path

from reportlab.lib import colors
from reportlab.lib.enums import TA_JUSTIFY, TA_LEFT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.pdfbase.pdfmetrics import stringWidth
from reportlab.pdfgen.canvas import Canvas
from reportlab.platypus import Paragraph, Table, TableStyle


OUT_DIR = Path("letters")
OUT_DIR.mkdir(exist_ok=True)

PAGE_WIDTH, PAGE_HEIGHT = A4
LEFT_MARGIN = 23 * mm
RIGHT_MARGIN = 22 * mm
CONTENT_WIDTH = PAGE_WIDTH - LEFT_MARGIN - RIGHT_MARGIN


@dataclass(frozen=True)
class ReferenceLetter:
    filename: str
    office_lines: tuple[str, ...]
    office_reference: str
    office_date: str
    recipient_lines: tuple[str, ...]
    candidate_line: str
    exam_line: str
    body_paragraphs: tuple[str, ...]
    sgpi_labels: tuple[str, ...] = ()
    sgpi_values: tuple[str, ...] = ()
    dispatch_reference: str = ""
    dispatch_date: str = ""
    copy_recipient_lines: tuple[str, ...] = ()
    copy_note: str = ""


BODY_STYLE = ParagraphStyle(
    "Body",
    fontName="Times-Roman",
    fontSize=11.5,
    leading=15,
    alignment=TA_JUSTIFY,
    firstLineIndent=18,
)

COPY_STYLE = ParagraphStyle(
    "Copy",
    fontName="Times-Roman",
    fontSize=10.8,
    leading=13.2,
    alignment=TA_LEFT,
)

SIGN_STYLE = ParagraphStyle(
    "Sign",
    fontName="Times-Roman",
    fontSize=11.5,
    leading=14,
    alignment=TA_LEFT,
)


def _draw_paragraph(canvas: Canvas, text: str, style: ParagraphStyle, x: float, y_top: float, width: float) -> float:
    paragraph = Paragraph(text, style)
    _, height = paragraph.wrap(width, PAGE_HEIGHT)
    paragraph.drawOn(canvas, x, y_top - height)
    return y_top - height


def _draw_underlined_center_text(canvas: Canvas, text: str, y: float, font_name: str, font_size: float) -> float:
    canvas.setFont(font_name, font_size)
    canvas.drawCentredString(PAGE_WIDTH / 2.0, y, text)
    text_width = stringWidth(text, font_name, font_size)
    underline_y = y - 2
    canvas.line((PAGE_WIDTH - text_width) / 2.0, underline_y, (PAGE_WIDTH + text_width) / 2.0, underline_y)
    return y - font_size - 6


def _draw_right_block(canvas: Canvas, lines: tuple[str, ...], x: float, y_top: float, font_size: float = 11.5) -> float:
    leading = 14
    canvas.setFont("Times-Roman", font_size)
    y = y_top
    for line in lines:
        canvas.drawString(x, y, line)
        y -= leading
    return y


def _draw_recipient_block(canvas: Canvas, lines: tuple[str, ...], x: float, y_top: float) -> float:
    leading = 14
    canvas.setFont("Times-Roman", 11.5)
    y = y_top
    for line in lines:
        canvas.drawString(x, y, line)
        y -= leading
    return y


def _draw_signature(canvas: Canvas, y_top: float) -> float:
    x = PAGE_WIDTH - RIGHT_MARGIN - (54 * mm)
    y = _draw_paragraph(canvas, "Yours faithfully,", SIGN_STYLE, x, y_top, 54 * mm)
    y = _draw_paragraph(canvas, "Sd/-", SIGN_STYLE, x + (18 * mm), y - 2, 36 * mm)
    canvas.setFont("Times-Bold", 12)
    canvas.drawString(x - 2, y - 4, "for ASSISTANT REGISTRAR")
    return y - 18


def _draw_copy_item(canvas: Canvas, number: int, text: str, y_top: float) -> float:
    item_text = f"{number}. {text}"
    return _draw_paragraph(canvas, item_text, COPY_STYLE, LEFT_MARGIN, y_top, CONTENT_WIDTH)


def _draw_sgpi_table(canvas: Canvas, labels: tuple[str, ...], values: tuple[str, ...], y_top: float) -> float:
    table = Table(
        [["Sem."] + list(labels), ["GPA"] + list(values)],
        colWidths=[17 * mm] + [20 * mm] * len(labels),
        rowHeights=[9 * mm, 9 * mm],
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


def _render_letter(letter: ReferenceLetter) -> Path:
    target = OUT_DIR / letter.filename
    canvas = Canvas(str(target), pagesize=A4)
    canvas.setTitle(letter.filename.replace("_", " ").replace(".pdf", ""))
    canvas.setStrokeColor(colors.black)
    canvas.setFillColor(colors.black)

    canvas.setFont("Times-Bold", 22)
    canvas.drawCentredString(PAGE_WIDTH / 2.0, PAGE_HEIGHT - (18 * mm), "University of Mumbai")

    _draw_right_block(canvas, letter.office_lines, PAGE_WIDTH - RIGHT_MARGIN - (50 * mm), PAGE_HEIGHT - (25 * mm))
    canvas.setFont("Times-Roman", 11.5)
    canvas.drawString(PAGE_WIDTH - RIGHT_MARGIN - (50 * mm), PAGE_HEIGHT - (129 * mm), letter.office_reference)
    canvas.drawString(PAGE_WIDTH - RIGHT_MARGIN - (50 * mm), PAGE_HEIGHT - (143 * mm), letter.office_date)

    recipient_bottom = _draw_recipient_block(canvas, letter.recipient_lines, LEFT_MARGIN, PAGE_HEIGHT - (73 * mm))
    y = recipient_bottom - 12

    y = _draw_underlined_center_text(canvas, letter.candidate_line, y, "Times-Bold", 11)
    y = _draw_underlined_center_text(canvas, letter.exam_line, y + 2, "Times-Bold", 11)

    canvas.setFont("Times-Roman", 11.5)
    canvas.drawString(LEFT_MARGIN, y - 12, "Sir/Madam,")
    y -= 24

    for paragraph in letter.body_paragraphs:
        y = _draw_paragraph(canvas, paragraph, BODY_STYLE, LEFT_MARGIN, y, CONTENT_WIDTH)
        y -= 8

    if letter.sgpi_labels and letter.sgpi_values:
        y = _draw_sgpi_table(canvas, letter.sgpi_labels, letter.sgpi_values, y - 2)
        y -= 14

    y = _draw_signature(canvas, y)

    divider_y = y - 6
    canvas.line(LEFT_MARGIN - 2, divider_y, PAGE_WIDTH - RIGHT_MARGIN + 2, divider_y)

    text_y = divider_y - 18
    canvas.setFont("Times-Roman", 11.5)
    canvas.drawString(LEFT_MARGIN, text_y, letter.dispatch_reference)
    canvas.drawCentredString(PAGE_WIDTH / 2.0, text_y, "Mumbai - 400 098.")
    canvas.drawRightString(PAGE_WIDTH - RIGHT_MARGIN, text_y, letter.dispatch_date)

    y = text_y - 20
    canvas.drawString(LEFT_MARGIN, y, "Copy forwarded with compliments for information to:-")
    y -= 14

    principal_block = "<br/>".join(letter.copy_recipient_lines)
    y = _draw_copy_item(canvas, 1, principal_block, y)
    y -= 12
    y = _draw_copy_item(canvas, 2, "The Director, C.C.F. for information and necessary action.", y)
    y -= 12
    _draw_copy_item(canvas, 3, letter.copy_note, y)

    canvas.setFont("Times-Bold", 12)
    canvas.drawRightString(PAGE_WIDTH - RIGHT_MARGIN, 30 * mm, "for ASSISTANT REGISTRAR")
    canvas.save()
    return target


def build_reference_letters() -> list[Path]:
    letters = [
        ReferenceLetter(
            filename="university_mumbai_rle_reference.pdf",
            office_lines=(
                "Result I",
                "Examination House",
                "Science Unit,",
                "C.S. Maharaj Bhavan,",
                "Vidyanagari,",
                "Santacruz (E),",
                "Mumbai - 400 098.",
            ),
            office_reference="No.Exam./Sc./790 of 2026.",
            office_date="13 February, 2026.",
            recipient_lines=(
                "Shri. Girkar Adnan Musa Shehnaz",
                "C/o. The Principal",
                "Anjuman-I-Islam's College of Hotel &",
                "Management Studies & Research",
                "92, Dr. D. N. Road, Opp. C. S. T.,",
                "Mumbai - 400 001.",
            ),
            candidate_line="(Candidate Seat No. 2195059 T.Y.B.Sc. (Hospitality Studies) (Sem. VI)(CBCS)",
            exam_line="Examination December, 2023)",
            body_paragraphs=(
                "With reference to your result at the T.Y.B.Sc. (Hospitality Studies) (Sem. VI)(CBCS) examination held in December, 2023, which was held in reserve, I am to inform you that, your result is hereby declared to have successful at the T.Y.B.Sc. (Hospitality Studies) (Sem. VI)(CBCS) examination with Final CGPI 7.08 :",
                "You are requested to collect your statement of marks from Chatrapati Shivaji Maharaj Bhavan, First Floor, Vidyanagari, Mumbai - 400 098.",
            ),
            sgpi_labels=("I", "II", "III", "IV", "V"),
            sgpi_values=("8.20", "8.40", "6.60", "9.00", "5.50"),
            dispatch_reference="No. Exam./Sc./793 of 2026.",
            dispatch_date="13 February, 2026.",
            copy_recipient_lines=(
                "The Principal,",
                "Anjuman-I-Islam's College of Hotel &",
                "Management Studies & Research",
                "92, Dr. D. N. Road, Opp. C. S. T.,",
                "Mumbai - 400 001.",
            ),
            copy_note="The Asstt. Registrar, Marks & Certificate Unit, Examination House. (Issued marksheet after verification from the original records). (R.D. - 04-May-2024 & Result amended on 13-Feb-2026) (As per Circular No. DBoE/ICC/2021-22/13, dated 07 September, 2021)",
        ),
        ReferenceLetter(
            filename="university_mumbai_rpv_reference.pdf",
            office_lines=(
                "Result I",
                "Examinations Section,",
                "Science Unit,",
                "C.S. Maharaj Bhavan,",
                "Vidyanagari,",
                "Santacruz (East),",
                "Mumbai - 400 098.",
            ),
            office_reference="No.Exam./Sc./669 of 2026.",
            office_date="11 February, 2026.",
            recipient_lines=(
                "Kum. Chaudhari Mansi Rajesh Vaishali",
                "C/o The Principal,",
                "Sahyog Pratishthan's",
                "Sahyog College of Management Studies",
                "Indraratna Palace, 'B'-wing, 2nd floor",
                "Jambhali Naka, Thane (W) - 400 601.",
            ),
            candidate_line="(Candidate Seat No. 1094660 T.Y.B.Sc. (Hospitality Studies) (Sem. VI)(CBCS)",
            exam_line="Examination June, 2024)",
            body_paragraphs=(
                "With reference to your result at the T.Y.B.Sc. (Hospitality Studies) (Sem. VI)(CBCS) examination held in June, 2024 which was held in RPV, I am to inform you that, as you have now submitted the list of eligible enrolled candidates downloaded from MKCL Portal to this unit that the eligibility has confirmed and your result is hereby declared to have Successful with Final CGPI 8.23 at the T.Y.B.Sc. (Hospitality Studies) (Sem. VI)(CBCS) Examination held in June, 2024.",
                "You are requested to collect your statement of marks from Chatrapati Shivaji Maharaj Bhavan, First Floor, Vidyanagari, Mumbai - 400 098.",
            ),
            dispatch_reference="No. Exam./Sc./672 of 2026.",
            dispatch_date="11 February, 2026.",
            copy_recipient_lines=(
                "The Principal,",
                "Sahyog Pratishthan's",
                "Sahyog College of Management Studies",
                "Indraratna Palace, 'B'-wing, 2nd floor",
                "Jambhali Naka, Thane (W) - 400 601.",
            ),
            copy_note="The Asstt. Registrar, Marks & Certificate Unit, Examination House. (Issued marksheet after verification from the original records). (R.D. - 22-Aug-2024 & Result amended on 10-Feb-2026) (As per Circular No. DBoE/ICC/2021-22/13, dated 07 September, 2021)",
        ),
    ]
    return [_render_letter(letter) for letter in letters]


if __name__ == "__main__":
    for path in build_reference_letters():
        print(path)

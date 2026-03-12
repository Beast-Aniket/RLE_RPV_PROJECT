"""Configurable PDF format standards for generated RLE/RPV letters."""

PDF_SETTINGS = {
    "logo_path": "unilogo.png",
    "university_title": "University of Mumbai",
    "office_lines": (
        "Result 1",
        "Examinations Section,",
        "Science Unit,",
        "C.S.Maharaj Bhavan,",
        "Vidyanagari,",
        "Santacruz (East),",
        "Mumbai - 400 098.",
    ),
    "office_reference_template": "No.Exam./Sc./______ of {year}.",
    "office_date_template": "{date}",
    "bottom_reference_template": "No. Exam. /Sc./ ______ of {year}.",
    "bottom_city": "Mumbai - 400 098.",
    "bottom_date_template": "{date}",
    "course_name_fallback": "T.Y.B.Sc. (Hospitality Studies) (Sem. VI)(CBCS)",
    "exam_session_fallback": "June, 2024",
    "college_name_template": "[Insert College Name Here - Code: {college_no}]",
    "college_address_lines": (
        "[Insert College Address Line 1]",
        "[Insert College Address Line 2]",
    ),
    "copy_college_address_placeholder": "[Insert College Address]",
    "collection_text": (
        "You are requested to collect your statement of marks from Chatrapati Shivaji Maharaj Bhavan, "
        "First Floor, Vidyanagari, Mumbai - 400 098."
    ),
    "salutation": "Sir/Madam,",
    "signatory": "for ASSISTANT REGISTRAR",
    "body_templates": {
        "RLE": (
            "With reference to your result at the {course_name} examination held in {exam_session}, "
            "which was held in reserve, I am to inform you that, your result is hereby declared to have "
            "successful at the {course_name} examination with Final CGPI '{cgpi}'"
        ),
        "RPV": (
            "With reference to your result at the {course_name} examination held in {exam_session} "
            "which was held in RPV, I am to inform you that, as you have now submitted the list of eligible "
            "enrolled candidates downloaded from MKCL portal to this unit that the eligibility has confirmed "
            "and your result is hereby declared to have Successful with Final CGPI '{cgpi}' at the {course_name} "
            "Examination held in {exam_session}."
        ),
    },
    "copy_note_template": (
        "The Asstt. Registrar, Marks & Certificate Unit, Examination House. (Issued marksheet after "
        "verification from the original records). (R.D. - ________ & Result amended on {amended_date})"
        "(As per Circular No. DBoEE/ICC/2021-22/13, dated. 07 September, 2021)"
    ),
}

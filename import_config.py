"""Configurable source-column alias mapping for student imports."""

COLUMN_ALIASES = {
    "name": ["name", "student_name", "student name", "fullname"],
    "prn": ["prn", "prn_no", "prn number"],
    "seat_no": ["seat_no", "seat number", "seatno", "seat"],
    "sex": ["sex", "gender"],
    "sem1_gpi": ["sem1", "sem1_gpi", "sem 1 gpi", "sgp1", "sgpi1", "sgpa1"],
    "sem2_gpi": ["sem2", "sem2_gpi", "sem 2 gpi", "sgp2", "sgpi2", "sgpa2"],
    "sem3_gpi": ["sem3", "sem3_gpi", "sem 3 gpi", "sgp3", "sgpi3", "sgpa3"],
    "sem4_gpi": ["sem4", "sem4_gpi", "sem 4 gpi", "sgp4", "sgpi4", "sgpa4"],
    "sem5_gpi": ["sem5", "sem5_gpi", "sem 5 gpi", "sgp5", "sgpi5", "sgpa5"],
    "sem6_gpi": ["sem6", "sem6_gpi", "sem 6 gpi", "sgp6", "sgpi6", "sgpa6"],
    "cgpi": ["cgpi", "c_gpi", "cgpa", "c_gpa"],
    "gcgpi": ["gcgpi", "g_cgpi", "gcgpa", "g_cgpa"],
    "remark": ["remark", "remarks"],
    "result_status": ["result_status", "status", "result", "rslt", "res"],
}

REQUIRED_FIELDS = ["name", "prn", "seat_no"]

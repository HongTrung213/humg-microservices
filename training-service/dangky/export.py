"""Xuất danh sách lớp theo đúng cấu trúc báo cáo DanhsachTATC của Trường (ghép từ class-registration-standalone)."""
import re
from io import BytesIO

from django.utils import timezone
from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, Side


def _semester_display(value):
    text = (value or "").strip()
    upper = text.upper().replace(" ", "")
    if upper.startswith("HK") and upper[2:].isdigit():
        return f"Học kỳ {int(upper[2:])}"
    if text.isdigit():
        return f"Học kỳ {int(text)}"
    return text or "Học kỳ"


def _split_vietnamese_name(full_name):
    """
    The original report stores 'Họ và tên SV' across two DATA columns:
    Họ + tên đệm | Tên.
    """
    parts = re.sub(r"\s+", " ", (full_name or "").strip()).split(" ")
    parts = [p for p in parts if p]
    if len(parts) <= 1:
        return (parts[0] if parts else "", "")
    return (" ".join(parts[:-1]), parts[-1])


def _build_group_report_sheet(workbook, campaign, group, sheet_title):
    """
    Rebuild one class list in the structure of DanhsachTATC20261(1).xls.

    Table structure:
      STT | Mã SV | Họ + tên đệm | Tên | Ngày sinh | Phái | Mã lớp | HL | Ghi chú

    Header C:D is merged and displayed as 'Họ và tên SV', while student data
    remains split across C and D like the original report.
    """
    ws = workbook.create_sheet(title=sheet_title[:31])

    subject_name = group.subject_name or campaign.name
    subject_code = group.subject_code or ""
    subject_label = subject_name + (f" ({subject_code})" if subject_code else "")
    semester_label = _semester_display(campaign.semester)
    year_label = campaign.academic_year or ""

    registrations = list(
        group.registrations
        .select_related("student")
        .filter(student__campaign=campaign)
        .order_by("student__full_name", "student__student_code")
    )

    # --- Report heading ---
    ws.merge_cells("A1:I1")
    ws["A1"] = "Mẫu in: M9311.001"
    ws["A1"].font = Font(name="Times New Roman", size=9)
    ws["A1"].alignment = Alignment(horizontal="left", vertical="center")

    ws.merge_cells("A2:I2")
    ws["A2"] = "Trường Đại Học Mỏ - Địa chất"
    ws["A2"].font = Font(name="Times New Roman", size=11, bold=True)
    ws["A2"].alignment = Alignment(horizontal="center", vertical="center")

    ws.merge_cells("A3:I3")
    ws["A3"] = "Quản lý đăng ký môn học"
    ws["A3"].font = Font(name="Times New Roman", size=11)
    ws["A3"].alignment = Alignment(horizontal="center", vertical="center")

    ws.merge_cells("A4:I4")
    ws["A4"] = f"Danh sách sinh viên đăng ký {semester_label.lower()} - Năm học {year_label}"
    ws["A4"].font = Font(name="Times New Roman", size=13, bold=True)
    ws["A4"].alignment = Alignment(horizontal="center", vertical="center")

    ws.merge_cells("A5:G5")
    ws["A5"] = f"Môn học: {subject_label}"
    ws["A5"].font = Font(name="Times New Roman", size=11, bold=True)
    ws["A5"].alignment = Alignment(horizontal="left", vertical="center")

    ws.merge_cells("H5:I5")
    ws["H5"] = f"Nhóm: {group.group_code}"
    ws["H5"].font = Font(name="Times New Roman", size=11, bold=True)
    ws["H5"].alignment = Alignment(horizontal="right", vertical="center")

    ws.merge_cells("A6:I6")
    ws["A6"] = f"Số sinh viên: {len(registrations)}"
    ws["A6"].font = Font(name="Times New Roman", size=10)
    ws["A6"].alignment = Alignment(horizontal="right", vertical="center")

    # --- Table header exactly follows the source report's logical layout ---
    header_row = 8
    ws.merge_cells(start_row=header_row, start_column=3, end_row=header_row, end_column=4)
    ws.cell(header_row, 1, "STT")
    ws.cell(header_row, 2, "Mã SV")
    ws.cell(header_row, 3, "Họ và tên SV")
    ws.cell(header_row, 5, "Ngày sinh")
    ws.cell(header_row, 6, "Phái")
    ws.cell(header_row, 7, "Mã lớp")
    ws.cell(header_row, 8, "HL")
    ws.cell(header_row, 9, "Ghi chú")

    thin = Side(style="thin", color="000000")
    border = Border(left=thin, right=thin, top=thin, bottom=thin)

    for col in range(1, 10):
        cell = ws.cell(header_row, col)
        cell.font = Font(name="Times New Roman", size=10, bold=True)
        cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
        cell.border = border

    # Merged D8 needs border as well.
    ws.cell(header_row, 4).border = border

    row_no = header_row + 1
    for index, registration in enumerate(registrations, start=1):
        student = registration.student
        family_middle, given_name = _split_vietnamese_name(student.full_name)

        values = [
            index,
            student.student_code,
            family_middle,
            given_name,
            student.date_of_birth.strftime("%d/%m/%Y"),
            student.gender,
            student.administrative_class,
            student.hl,
            student.note,
        ]

        for col, value in enumerate(values, start=1):
            cell = ws.cell(row_no, col, value)
            cell.font = Font(name="Times New Roman", size=10)
            cell.alignment = Alignment(
                horizontal="center" if col in (1, 2, 5, 6, 8) else "left",
                vertical="center",
                wrap_text=True,
            )
            cell.border = border

        ws.row_dimensions[row_no].height = 21
        row_no += 1

    # Keep a bordered empty row when the group has no registrations.
    if not registrations:
        for col in range(1, 10):
            ws.cell(row_no, col).border = border
        ws.merge_cells(start_row=row_no, start_column=1, end_row=row_no, end_column=9)
        ws.cell(row_no, 1, "Chưa có sinh viên đăng ký.")
        ws.cell(row_no, 1).font = Font(name="Times New Roman", size=10, italic=True)
        ws.cell(row_no, 1).alignment = Alignment(horizontal="center")
        row_no += 1

    # --- Footer modeled after the source print report ---
    footer_row = row_no + 2

    ws.merge_cells(start_row=footer_row, start_column=6, end_row=footer_row, end_column=9)
    ws.cell(footer_row, 6, "Ngày.......tháng........năm..........")
    ws.cell(footer_row, 6).font = Font(name="Times New Roman", size=10, italic=True)
    ws.cell(footer_row, 6).alignment = Alignment(horizontal="center")

    ws.merge_cells(start_row=footer_row + 1, start_column=6, end_row=footer_row + 1, end_column=9)
    ws.cell(footer_row + 1, 6, "Người lập biểu")
    ws.cell(footer_row + 1, 6).font = Font(name="Times New Roman", size=10, bold=True)
    ws.cell(footer_row + 1, 6).alignment = Alignment(horizontal="center")

    ws.merge_cells(start_row=footer_row + 3, start_column=1, end_row=footer_row + 3, end_column=4)
    ws.cell(
        footer_row + 3,
        1,
        f"Ngày in : {timezone.localtime().strftime('%d/%m/%Y %H:%M')}",
    )
    ws.cell(footer_row + 3, 1).font = Font(name="Times New Roman", size=8)

    # Widths tuned to the original 9-column report.
    widths = {
        "A": 6.5,   # STT
        "B": 15.5,  # MSSV
        "C": 21.0,  # Họ + đệm
        "D": 12.5,  # Tên
        "E": 14.0,  # Ngày sinh
        "F": 9.0,   # Phái
        "G": 18.0,  # Mã lớp
        "H": 8.0,   # HL
        "I": 20.0,  # Ghi chú
    }
    for col, width in widths.items():
        ws.column_dimensions[col].width = width

    ws.row_dimensions[1].height = 18
    ws.row_dimensions[2].height = 20
    ws.row_dimensions[3].height = 18
    ws.row_dimensions[4].height = 25
    ws.row_dimensions[5].height = 21
    ws.row_dimensions[6].height = 18
    ws.row_dimensions[header_row].height = 30

    ws.freeze_panes = f"A{header_row + 1}"
    ws.sheet_view.showGridLines = False

    ws.page_setup.orientation = "landscape"
    ws.page_setup.paperSize = ws.PAPERSIZE_A4
    ws.page_setup.fitToWidth = 1
    ws.page_setup.fitToHeight = 0
    ws.sheet_properties.pageSetUpPr.fitToPage = True
    ws.print_title_rows = f"1:{header_row}"
    ws.print_area = f"A1:I{footer_row + 3}"

    ws.page_margins.left = 0.25
    ws.page_margins.right = 0.25
    ws.page_margins.top = 0.35
    ws.page_margins.bottom = 0.35
    ws.page_margins.header = 0.1
    ws.page_margins.footer = 0.1

    return ws


def _xlsx_bytes(workbook):
    out = BytesIO()
    workbook.save(out)
    return out.getvalue()


def export_group(campaign, group):
    wb = Workbook()
    wb.remove(wb.active)
    _build_group_report_sheet(wb, campaign, group, 'Page 1')
    return _xlsx_bytes(wb)


def export_campaign(campaign):
    wb = Workbook()
    wb.remove(wb.active)
    groups = campaign.groups.prefetch_related('registrations__student').order_by('group_code')
    if not groups.exists():
        ws = wb.create_sheet(title='DanhSach')
        ws['A1'] = 'Chưa có lớp trong đợt đăng ký.'
    else:
        for group in groups:
            _build_group_report_sheet(wb, campaign, group, f'Nhóm {group.group_code}')
    return _xlsx_bytes(wb)

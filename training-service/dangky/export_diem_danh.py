"""Danh sách điểm danh theo mẫu của Trung tâm (port V17/V18 của phần mềm TATC).

Một file cả đợt: "Tổng hợp", "Chưa đăng ký" (sinh viên bảo lưu xếp cuối) rồi mỗi nhóm một sheet điểm danh
15 buổi. Đợt phân lớp bồi dưỡng CĐR ghi tên lớp theo loại (Tin học / Ngoại ngữ) thay cho "TATC".
"""
from collections import OrderedDict
import re

from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter
from openpyxl.worksheet.page import PageMargins

from io import BytesIO

from .de_xuat import deferred_ids
from .models import Registration, StudentRequest
from .modes import LearningMode

SESSIONS = 15
FONT = "Times New Roman"
THIN = Side(style="thin", color="000000")
BOX = Border(left=THIN, right=THIN, top=THIN, bottom=THIN)
CENTER = Alignment(horizontal="center", vertical="center", wrap_text=True)
LEFT = Alignment(horizontal="left", vertical="center", wrap_text=True)
GREY = PatternFill("solid", fgColor="EDEDED")

BASES = "aăâbcdđeêfghijklmnoôơpqrstuưvwxyz"
LETTERS = {}
for _base, _forms in {
    "a": "aàảãáạ", "ă": "ăằẳẵắặ", "â": "âầẩẫấậ", "e": "eèẻẽéẹ", "ê": "êềểễếệ", "i": "iìỉĩíị",
    "o": "oòỏõóọ", "ô": "ôồổỗốộ", "ơ": "ơờởỡớợ", "u": "uùủũúụ", "ư": "ưừửữứự", "y": "yỳỷỹýỵ",
}.items():
    for _tone, _char in enumerate(_forms):
        LETTERS[_char] = (BASES.index(_base), _tone)


def split_name(full_name):
    parts = (full_name or "").split()
    return (" ".join(parts[:-1]), parts[-1]) if len(parts) > 1 else ("", "".join(parts))


def vietnamese_key(text):
    import unicodedata
    text = unicodedata.normalize("NFC", text.casefold())
    pairs = [LETTERS.get(c, (BASES.find(c) if c in BASES else -1, 0)) for c in text]
    return [p[0] for p in pairs], [p[1] for p in pairs]


def name_key(student):
    family, given = split_name(student.full_name)
    return vietnamese_key(given), vietnamese_key(family), student.student_code


def schedule_text(group):
    """Thứ 5, 6, 7 tiết 9, 10, 11 (15h00 – 17h30), combining days with the same hours and dates."""
    slots = OrderedDict()
    for s in group.schedules.all():
        key = (s.start_period, s.number_of_periods, s.time_label, s.room, s.start_date, s.end_date)
        slots.setdefault(key, []).append(s.day_of_week)
    lines = []
    for (first, count, hours, room, start, end), days in slots.items():
        week = [str(d) for d in days if d != 8]
        text = "thứ " + ", ".join(week) if week else ""
        if 8 in days:
            text += (", " if text else "") + "Chủ nhật"
        text += " tiết " + ", ".join(str(first + i) for i in range(count))
        if hours:
            text += f" ({hours})"
        if room:
            text += f", {room}"
        if start and end:
            text += f", từ {start:%d/%m/%Y} đến {end:%d/%m/%Y}"
        lines.append(text)
    mode = f" · {group.get_learning_mode_display()}" if group.learning_mode else ""
    return "Thời gian học: " + ("; ".join(lines) or "chưa xếp lịch") + mode, len(lines)


def class_title(campaign):
    """Tên lớp trên tiêu đề: đợt phân lớp bồi dưỡng CĐR theo loại, đợt TATC / TĐNN giữ "LỚP TATC"."""
    return {"CDR_TH": "LỚP BỒI DƯỠNG CĐR TIN HỌC", "CDR_NN": "LỚP BỒI DƯỠNG CĐR NGOẠI NGỮ"}.get(campaign.loai, "LỚP TATC")


def put(ws, row, col, value="", *, size=11, bold=False, align=LEFT, box=False, italic=False):
    cell = ws.cell(row, col)
    cell.value = value
    if isinstance(value, str) and value:
        cell.data_type = "s"  # Never let a name or note become a formula.
    cell.font = Font(name=FONT, size=size, bold=bold, italic=italic)
    cell.alignment = align
    if box:
        cell.border = BOX
    return cell


def widths(ws, sizes):
    for i, width in enumerate(sizes, 1):
        ws.column_dimensions[get_column_letter(i)].width = width


def page(ws, last_col, last_row, header_row, header_rows=1):
    ws.page_setup.orientation = "landscape"
    ws.page_setup.paperSize = ws.PAPERSIZE_A4
    ws.page_setup.fitToWidth, ws.page_setup.fitToHeight = 1, 0
    ws.sheet_properties.pageSetUpPr.fitToPage = True
    ws.page_margins = PageMargins(left=.3, right=.3, top=.4, bottom=.4, header=.15, footer=.15)
    ws.print_area = f"A1:{get_column_letter(last_col)}{last_row}"
    ws.print_title_rows = f"{header_row - header_rows + 1}:{header_row}"


def attendance_sheet(workbook, campaign, group):
    title = re.sub(r"[\[\]:*?/\\]", "-", f"Nhóm {group.group_code}")[:31]
    ws = workbook.create_sheet(title)
    regs = group.registrations.filter(student__campaign=campaign).select_related("student")
    students = sorted((r.student for r in regs), key=name_key)
    first = 6                       # A STT, B MSSV, C:D name, E phone, then the sessions.
    total, note = first + SESSIONS, first + SESSIONS + 1

    ws.merge_cells("A1:E1")
    put(ws, 1, 1, "TRƯỜNG ĐẠI HỌC MỎ - ĐỊA CHẤT", size=12)
    ws.merge_cells("A2:E2")
    put(ws, 2, 1, "TT NGOẠI NGỮ - TIN HỌC HUMG", size=12, bold=True)
    ws.merge_cells(start_row=1, end_row=1, start_column=first, end_column=note)
    put(ws, 1, first, f"DANH SÁCH SINH VIÊN {class_title(campaign)} NHÓM {group.group_code}", size=14, bold=True, align=CENTER)
    term = " - ".join(x for x in (campaign.semester, campaign.academic_year) if x)
    ws.merge_cells(start_row=2, end_row=2, start_column=first, end_column=note)
    put(ws, 2, first, f"{campaign.name}{' · ' + term if term else ''}", align=CENTER)
    ws.merge_cells("A3:E3")
    subject = group.subject_name + (f" ({group.subject_code})" if group.subject_code else "")
    put(ws, 3, 1, f"Môn học: {subject}" if subject else "")
    ws.merge_cells(start_row=3, end_row=3, start_column=first, end_column=note)
    put(ws, 3, first, "GV:", size=12, bold=True)
    ws.merge_cells("A4:E4")
    put(ws, 4, 1, f"Sĩ số: {len(students)}/{group.capacity} sinh viên")
    ws.merge_cells(start_row=4, end_row=4, start_column=first, end_column=note)
    text, lines = schedule_text(group)
    put(ws, 4, first, text)
    ws.row_dimensions[1].height = 19.5
    ws.row_dimensions[4].height = 15.75 * max(1, lines, -(-len(text) // 105))

    head = 6
    labels = ["STT", "Mã SV", "Họ và tên SV", None, "SĐT", *range(1, SESSIONS + 1), "Tổng số", "GHI CHÚ"]
    for col, label in enumerate(labels, 1):
        put(ws, head, col, label, bold=True, align=CENTER, box=True)
        put(ws, head + 1, col, None, size=9, align=CENTER, box=True)  # Room for the date of each session.
        if col <= 5 and col not in (3, 4) or col >= total:
            ws.merge_cells(start_row=head, end_row=head + 1, start_column=col, end_column=col)
    ws.merge_cells(start_row=head, end_row=head + 1, start_column=3, end_column=4)
    ws.row_dimensions[head].height, ws.row_dimensions[head + 1].height = 23.25, 25.5
    row = head = head + 1
    for index, student in enumerate(students, 1):
        row += 1
        family, given = split_name(student.full_name)
        for col, value in enumerate([index, student.student_code, family, given, student.phone], 1):
            put(ws, row, col, value or "", box=True, align=CENTER if col in (1, 2, 5) else LEFT)
        ws.cell(row, 3).border = Border(left=THIN, top=THIN, bottom=THIN)
        ws.cell(row, 4).border = Border(right=THIN, top=THIN, bottom=THIN)
        for col in range(first, note):
            put(ws, row, col, None, size=9, align=CENTER, box=True)
        put(ws, row, note, student.note or "", size=10, box=True)
        ws.row_dimensions[row].height = 20.1
    if not students:
        row += 1
        ws.merge_cells(start_row=row, end_row=row, start_column=1, end_column=note)
        put(ws, row, 1, "Chưa có sinh viên đăng ký.", italic=True, align=CENTER)
    widths(ws, [5.6, 13.4, 19.5, 9, 12.5, *[4.3] * SESSIONS, 6.5, 17])
    ws.freeze_panes = f"{get_column_letter(first)}{head + 1}"
    page(ws, note, row, head, 2)
    return ws


def list_sheet(workbook, campaign, title, heading, rows, with_group):
    """Flat list. rows are (student, group code, status text)."""
    ws = workbook.create_sheet(title)
    labels = ["STT", "Mã SV", "Họ và tên SV", None, "SĐT", "Khóa", "Hình thức học"]
    sizes = [5.6, 13.4, 21, 9.5, 12.5, 9, 14]
    if with_group:
        labels.append("Nhóm")
        sizes.append(9)
    labels += ["Trạng thái", "GHI CHÚ"]
    sizes += [38, 28]
    last = len(labels)
    ws.merge_cells("A1:E1")
    put(ws, 1, 1, "TRƯỜNG ĐẠI HỌC MỎ - ĐỊA CHẤT", size=12)
    ws.merge_cells("A2:E2")
    put(ws, 2, 1, "TT NGOẠI NGỮ - TIN HỌC HUMG", size=12, bold=True)
    ws.merge_cells(start_row=3, end_row=3, start_column=1, end_column=last)
    put(ws, 3, 1, heading, size=14, bold=True, align=CENTER)
    ws.merge_cells(start_row=4, end_row=4, start_column=1, end_column=last)
    put(ws, 4, 1, f"{campaign.name} · {len(rows)} sinh viên", align=CENTER)
    ws.row_dimensions[3].height = 24
    head = 6
    for col, label in enumerate(labels, 1):
        put(ws, head, col, label, bold=True, align=CENTER, box=True)
    ws.merge_cells(start_row=head, end_row=head, start_column=3, end_column=4)
    ws.row_dimensions[head].height = 26
    row = head
    for index, (student, code, status) in enumerate(rows, 1):
        row += 1
        family, given = split_name(student.full_name)
        values = [index, student.student_code, family, given, student.phone, student.cohort,
                  student.get_learning_mode_display()]
        if with_group:
            values.append(code)
        values += [status, student.note or ""]
        for col, value in enumerate(values, 1):
            put(ws, row, col, value, box=True, align=LEFT if col in (3, 4, last - 1, last) else CENTER)
        longest = max(len(status) / 36, len(student.note or "") / 26, 1)
        ws.row_dimensions[row].height = 20.1 if longest <= 1 else 15 * (int(longest) + 1)
    if not rows:
        row += 1
        ws.merge_cells(start_row=row, end_row=row, start_column=1, end_column=last)
        put(ws, row, 1, "Không có sinh viên.", italic=True, align=CENTER)
    else:
        ws.auto_filter.ref = f"A{head}:{get_column_letter(last)}{row}"
    widths(ws, sizes)
    ws.freeze_panes = f"E{head + 1}"
    page(ws, last, row, head)


def group_workbook(campaign, group):
    workbook = Workbook()
    workbook.remove(workbook.active)
    attendance_sheet(workbook, campaign, group)
    return workbook


def campaign_workbook(campaign):
    """One file: everyone, students without a class, then one attendance sheet per group."""
    workbook = Workbook()
    workbook.remove(workbook.active)
    codes = dict(Registration.objects.filter(student__campaign=campaign).values_list("student_id", "group__group_code"))
    deferred = deferred_ids(campaign)
    pending = {r.student_id: r for r in StudentRequest.objects.filter(
        student__campaign=campaign, status=StudentRequest.Status.PENDING)}

    def status(student):
        if student.pk in codes:
            text = "Đã đăng ký"
        elif student.pk in deferred:
            text = f"Bảo lưu đợt sau: {deferred[student.pk]}"
        else:
            text = "Chưa đăng ký"
        if student.pk in pending:
            text += f" · Chờ duyệt: {pending[student.pk].summary}"
        return text

    students = sorted(campaign.students.all(), key=name_key)
    rows = [(s, codes.get(s.pk, ""), status(s)) for s in students]
    missing = [r for r in rows if r[0].pk not in codes]
    if campaign.mode_based:
        order = {mode: i for i, mode in enumerate(LearningMode.values)}
        missing.sort(key=lambda r: (r[0].pk in deferred, order.get(r[0].learning_mode, 9)))
    list_sheet(workbook, campaign, "Tổng hợp", "DANH SÁCH TỔNG HỢP SINH VIÊN", rows, True)
    list_sheet(workbook, campaign, "Chưa đăng ký", "DANH SÁCH SINH VIÊN CHƯA ĐĂNG KÝ LỚP", missing, False)
    for group in campaign.groups.prefetch_related("schedules").order_by("group_code"):
        if group.active or group.registrations.exists():
            attendance_sheet(workbook, campaign, group)
    return workbook


def to_bytes(workbook):
    out = BytesIO()
    workbook.save(out)
    return out.getvalue()

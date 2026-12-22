"""Excel import adapters for the Centre's existing .xls/.xlsx files.

The parser intentionally lives outside views/models. If a future export from the source
system changes header layout, only this module should need adjusting.
"""
from __future__ import annotations

from datetime import date, datetime
import re
import unicodedata
import pandas as pd
from .modes import mode_for


def _norm(value):
    if value is None or pd.isna(value):
        return ""
    if isinstance(value, float) and value.is_integer():
        return str(int(value))
    return re.sub(r"\s+", " ", str(value).strip())


def _key(value):
    text = _norm(value).lower().replace("đ", "d")
    # Robustly removes every Vietnamese tone/diacritic, including ố, ế, ộ, ừ, ...
    text = "".join(ch for ch in unicodedata.normalize("NFD", text) if not unicodedata.combining(ch))
    return re.sub(r"\s+", " ", text).strip()


def _read_all(source):
    # pandas selects xlrd for .xls and openpyxl for .xlsx.
    if hasattr(source, "seek"):
        source.seek(0)
    with pd.ExcelFile(source) as book:
        dedicated = [name for name in book.sheet_names if mode_for(name)]
        return book.parse(sheet_name=dedicated or None, header=None, dtype=object)


def _row_text(df, row_index):
    return " | ".join(_key(x) for x in df.iloc[row_index].tolist())


def _find_header(df, required_groups):
    """Find a header row; also tolerates a two-row header."""
    limit = min(len(df), 100)
    for i in range(limit):
        texts = [_row_text(df, i)]
        if i + 1 < limit:
            texts.append(texts[0] + " | " + _row_text(df, i + 1))
        for joined in texts:
            if all(any(_key(term) in joined for term in alternatives) for alternatives in required_groups):
                return i
    raise ValueError("Không tự nhận diện được dòng tiêu đề của file Excel.")


def _combined_headers(df, header_row):
    current = [_norm(x) for x in df.iloc[header_row].tolist()]
    if header_row + 1 >= len(df):
        return current, header_row + 1

    nxt = [_norm(x) for x in df.iloc[header_row + 1].tolist()]
    # If current row is a merged/group header, combine it with the next row.
    nonempty_current = sum(bool(x) for x in current)
    nonempty_next = sum(bool(x) for x in nxt)
    if nonempty_next >= 2 and nonempty_current < len(current) * 0.75:
        merged = []
        parent = ""
        for a, b in zip(current, nxt):
            if a:
                parent = a
            merged.append(" ".join(x for x in [parent, b] if x).strip())
        return merged, header_row + 2
    return current, header_row + 1


def _find_col(headers, aliases, required=True):
    normalized = [_key(h) for h in headers]
    for alias in aliases:
        needle = _key(alias)
        for i, header in enumerate(normalized):
            if header == needle or needle in header:
                return i
    if required:
        raise ValueError(f"Thiếu cột bắt buộc: {aliases[0]}")
    return None


def _to_date(value):
    if value is None or pd.isna(value) or _norm(value) == "":
        return None
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        try:
            return (datetime(1899, 12, 30) + pd.to_timedelta(float(value), unit="D")).date()
        except Exception:
            pass
    text = _norm(value)
    for fmt in ("%d/%m/%Y", "%d-%m-%Y", "%Y-%m-%d", "%d/%m/%y"):
        try:
            return datetime.strptime(text, fmt).date()
        except ValueError:
            pass
    return pd.to_datetime(text, dayfirst=True, errors="raise").date()



def _looks_like_date(value):
    """True only for a plausible student date value."""
    try:
        parsed = _to_date(value)
        return parsed is not None and 1900 <= parsed.year <= 2100
    except Exception:
        return False


def _group_code(value):
    text = _norm(value)
    if re.fullmatch(r"\d+", text):
        number = int(text)
        return f"{number:02d}" if number < 100 else str(number)
    return text


def _as_int(value):
    if value is None or pd.isna(value) or _norm(value) == "":
        return None
    try:
        return int(float(value))
    except Exception:
        match = re.search(r"\d+", _norm(value))
        return int(match.group()) if match else None


def _student_code_candidate(value):
    """
    MSSV thực tế của Trung tâm là chuỗi số dài (ví dụ 2521050331).
    _norm() đã xử lý trường hợp Excel trả 2521050331.0.
    """
    raw = re.sub(r"\s+", "", _norm(value))
    if re.fullmatch(r"\d{8,15}", raw):
        return raw
    return None


def _birth_date_candidate(value):
    """
    Chỉ nhận một giá trị là ngày sinh khi nó parse được thành ngày hợp lệ
    và nằm trong khoảng tuổi hợp lý của người học.
    """
    try:
        parsed = _to_date(value)
    except Exception:
        return None

    if not parsed:
        return None

    today = date.today()
    # Rộng đủ cho sinh viên/học viên đặc thù, nhưng loại các ngày in báo cáo.
    if parsed.year < 1940 or parsed > today:
        return None
    if parsed.year > today.year - 12:
        return None
    return parsed


def _extract_student_from_row(row):
    """
    Chủ động nhận diện một dòng sinh viên, không phụ thuộc header.

    Mẫu file thật có dạng:
      STT | Mã SV | Họ + tên đệm | Tên | Ngày sinh | Phái | Mã lớp | HL | Ghi chú

    Ví dụ:
      1 | 2521050331 | Nguyễn Quốc | Anh | 11/12/2007 | Nam | DCCTCT70A1 | | |

    Rule:
      - tìm MSSV ở bất kỳ cột nào;
      - tìm ngày sinh đầu tiên ở bên phải MSSV;
      - ghép TẤT CẢ ô text giữa MSSV và ngày sinh thành họ tên;
      - sau ngày sinh, chủ động tìm Phái rồi Mã lớp.
    """
    values = list(row.tolist() if hasattr(row, "tolist") else row)

    for code_idx, raw_code in enumerate(values):
        student_code = _student_code_candidate(raw_code)
        if not student_code:
            continue

        # File report Stimulsoft có nhiều cột trống do merged cells.
        # Trong file DanhsachTATC20261(1).xls thực tế:
        #   MSSV = col 1, Họ + đệm = col 3, Tên = col 7, Ngày sinh = col 9.
        # Vì vậy KHÔNG giới hạn khoảng cách cột. Chỉ cần tìm ngày sinh hợp lệ
        # đầu tiên ở bên phải MSSV trên chính dòng đó.
        dob_idx = None
        dob = None
        for idx in range(code_idx + 1, len(values)):
            candidate = _birth_date_candidate(values[idx])
            if candidate:
                dob_idx = idx
                dob = candidate
                break

        if dob_idx is None:
            continue

        # Mọi ô có nội dung giữa MSSV và ngày sinh là thành phần họ tên.
        name_parts = []
        for idx in range(code_idx + 1, dob_idx):
            part = _norm(values[idx])
            if not part:
                continue
            # Loại giá trị số/marker bất thường nếu report chèn thêm cột phụ.
            if re.fullmatch(r"\d+(?:\.0+)?", part):
                continue
            name_parts.append(part)

        full_name = re.sub(r"\s+", " ", " ".join(name_parts)).strip()
        if not full_name:
            continue

        # Tìm giới tính ở vài ô ngay sau ngày sinh.
        gender_idx = None
        gender = ""
        gender_aliases = {
            "nam": "Nam",
            "nu": "Nữ",
            "male": "Nam",
            "female": "Nữ",
        }
        for idx in range(dob_idx + 1, min(len(values), dob_idx + 4)):
            key = _key(values[idx])
            if key in gender_aliases:
                gender_idx = idx
                gender = gender_aliases[key]
                break

        # Mã lớp: ưu tiên ô đầu tiên có nội dung sau giới tính.
        # Nếu file không có giới tính thì tìm từ ngay sau DOB.
        administrative_class = ""
        administrative_class_idx = None
        class_start = (gender_idx + 1) if gender_idx is not None else (dob_idx + 1)
        for idx in range(class_start, len(values)):
            candidate = _norm(values[idx])
            if not candidate:
                continue
            key = _key(candidate)
            if key in {"x", "hl", "ghi chu", "ghi chú"}:
                continue
            # Mã lớp của Trung tâm thường không có khoảng trắng và có cả chữ + số.
            compact = re.sub(r"\s+", "", candidate)
            if re.search(r"[A-Za-zÀ-ỹ]", compact) and re.search(r"\d", compact):
                administrative_class = compact
                administrative_class_idx = idx
                break

        # Preserve HL / Ghi chú from the report. In the current Stimulsoft export
        # these cells can be separated by several blank/merged columns.
        hl = ""
        note = ""
        if administrative_class_idx is not None:
            trailing = [
                _norm(values[idx])
                for idx in range(administrative_class_idx + 1, len(values))
                if _norm(values[idx])
            ]
            for candidate in trailing:
                if not hl and _key(candidate) in {"x"}:
                    hl = candidate
                    continue
                if _key(candidate) in {"hl", "ghi chu", "ghi chú"}:
                    continue
                if not note:
                    note = candidate

        return {
            "student_code": student_code,
            "full_name": full_name,
            "date_of_birth": dob,
            "gender": gender,
            "administrative_class": administrative_class,
            "hl": hl,
            "note": note,
        }

    return None


def _context_group_from_row(values):
    """Read report metadata such as: Nhóm: | 01."""
    for idx, value in enumerate(values):
        raw = _norm(value)
        if not raw:
            continue
        key = _key(raw).strip().rstrip(":")
        if key == "nhom" or key.startswith("nhom "):
            inline = re.search(r"\bnh[oóòỏõọôốồổỗộơớờởỡợ]*m\s*:?\s*(\d{1,4})\b", raw, re.I)
            if inline:
                return _group_code(inline.group(1))

            for next_idx in range(idx + 1, len(values)):
                candidate = _norm(values[next_idx])
                if not candidate:
                    continue
                if re.fullmatch(r"\d{1,4}(?:\.0+)?", candidate):
                    return _group_code(candidate)
                break
    return None


def _context_subject_code_from_row(values):
    """
    Read report metadata such as:
      Môn học: Tiếng Anh tăng cường 2 (7010611)
    """
    joined = " ".join(_norm(value) for value in values if _norm(value))
    if "mon hoc" not in _key(joined):
        return None

    match = re.search(r"\((\d{5,20})\)", joined)
    if match:
        return match.group(1)

    # Fallback: first long numeric code on a Môn học metadata row.
    match = re.search(r"\b(\d{5,20})\b", joined)
    return match.group(1) if match else None


def parse_students(source):
    """
    Parse the Centre's class-list report.

    The report is NOT just a whitelist. It also carries the initial class:
      Môn học: ... (7010611)
      Nhóm: 01
      STT | Mã SV | Họ + tên đệm | Tên | Ngày sinh | ...

    Every parsed student therefore returns:
      student_code, full_name, DOB, gender, administrative_class, HL, note,
      group_code, subject_code.

    Group context persists until the next "Nhóm:" metadata row.
    """
    from .roster import flat_roster
    books = _read_all(source)
    flat = flat_roster(books)
    if flat is not None:
        return flat

    rows = []
    seen = {}
    current_group = None
    current_subject_code = None
    missing_group_students = []

    for _, df in books.items():
        for _, row in df.iterrows():
            values = list(row.tolist())

            detected_subject = _context_subject_code_from_row(values)
            if detected_subject:
                current_subject_code = detected_subject

            detected_group = _context_group_from_row(values)
            if detected_group:
                current_group = detected_group

            student = _extract_student_from_row(row)
            if not student:
                continue

            if not current_group:
                missing_group_students.append(student["student_code"])
                continue

            student["group_code"] = current_group
            student["subject_code"] = current_subject_code or ""

            previous = seen.get(student["student_code"])
            if previous:
                if previous["group_code"] != student["group_code"]:
                    raise ValueError(
                        f"Sinh viên {student['student_code']} xuất hiện ở nhiều nhóm: "
                        f"{previous['group_code']} và {student['group_code']}."
                    )
                continue

            seen[student["student_code"]] = student
            rows.append(student)

    if missing_group_students:
        preview = ", ".join(missing_group_students[:5])
        raise ValueError(
            "Có sinh viên không xác định được Nhóm từ file: "
            f"{preview}"
            + ("..." if len(missing_group_students) > 5 else "")
        )

    if not rows:
        raise ValueError(
            "Không tự nhận diện được danh sách sinh viên có Nhóm + MSSV + Ngày sinh."
        )

    return rows


def parse_timetable(source):
    books = _read_all(source)
    groups = {}
    pending = set()
    for title, data in books.items():
        if _key(title) == "tong hop & dieu phoi":
            for values in data.itertuples(index=False, name=None):
                if len(values) > 14 and _key(values[14]) == "cho xac nhan":
                    pending.add(_group_code(values[0]))

    for title, df in books.items():
        if "TKB môn học" in books and title != "TKB môn học":
            continue
        # File TKB hiện tại là report Stimulsoft. Dòng ngay trước header có text
        # "Ngày bắt đầu học kỳ...", nên thuật toán ghép header 2 dòng có thể nhận nhầm
        # dòng đó + header thật. Ta dò trực tiếp một dòng có đủ các cột bắt buộc.
        header_row = None
        headers = None
        c_group = c_cap = c_day = c_start = None
        for i in range(min(len(df), 120)):
            candidate = [_norm(x) for x in df.iloc[i].tolist()]
            try:
                cg = next((j for j, x in enumerate(candidate) if _key(x) in {"nhom","nhom lop","nh"}), None)
                if cg is None:
                    continue
                cc = _find_col(candidate, ["Số SV", "Số sinh viên"])
                cd = next((j for j, x in enumerate(candidate) if _key(x) in {"thu","thu hoc"}), None)
                if cd is None:
                    continue
                cs = _find_col(candidate, ["Tiết bắt đầu", "Tiết BĐ", "Tiết"])
            except ValueError:
                continue
            header_row = i
            headers = candidate
            c_group, c_cap, c_day, c_start = cg, cc, cd, cs
            break

        if header_row is None:
            continue

        data_start = header_row + 1
        c_num = _find_col(headers, ["Số tiết"], required=False)
        c_room = _find_col(headers, ["Phòng", "Phòng học"], required=False)
        c_from = _find_col(headers, ["Từ ngày", "Ngày bắt đầu", "Bắt đầu"], required=False)
        c_to = _find_col(headers, ["Đến ngày", "Ngày kết thúc", "Kết thúc"], required=False)
        # File TKB Stimulsoft của Trung tâm dùng 1 cột "Thời gian học"
        # dạng: 17/09/2026 - 05/11/2026 thay vì 2 cột Từ ngày/Đến ngày.
        c_time_range = _find_col(headers, ["Thời gian học"], required=False)
        c_subject = _find_col(headers, ["Tên môn", "Môn học", "Tên học phần"], required=False)
        c_subject_code = _find_col(headers, ["Mã môn", "Mã học phần", "Mã MH"], required=False)

        c_mode = _find_col(headers, ["Hình thức học", "Hình thức"], required=False)
        c_hours = _find_col(headers, ["Khung giờ"], required=False)
        section = mode_for(title)
        last_mode = section
        last_group = None
        last_capacity = None
        last_subject = ""
        last_subject_code = ""

        for idx, row in df.iloc[data_start:].iterrows():
            heading = _key(row.iloc[0])
            if not _norm(row.iloc[c_day]) and ("hoc truc tiep" in heading or "hoc truc tuyen" in heading):
                section = "ONLINE" if "hoc truc tuyen" in heading else "OFFLINE"
                last_mode = section
                last_group = last_capacity = None
                continue
            raw_group = _group_code(row.iloc[c_group])
            if raw_group and _key(raw_group) not in {"nhom", "nhom lop", "nh"}:
                if last_group != raw_group:
                    last_mode = section
                    last_capacity = None
                last_group = raw_group
            if c_mode is not None and _norm(row.iloc[c_mode]):
                last_mode = mode_for(row.iloc[c_mode])
                if not last_mode and _norm(row.iloc[c_day]):
                    raise ValueError(f"TKB dòng {idx+1} sai hình thức học.")

            cap = _as_int(row.iloc[c_cap])
            if cap is not None and cap > 0:
                last_capacity = cap

            if c_subject is not None and _norm(row.iloc[c_subject]):
                candidate_subject = _norm(row.iloc[c_subject])
                if _key(candidate_subject) not in {"ten mon hoc", "ten mon", "mon hoc", "ten hoc phan"}:
                    last_subject = candidate_subject
            if c_subject_code is not None and _norm(row.iloc[c_subject_code]):
                candidate_code = _norm(row.iloc[c_subject_code])
                if _key(candidate_code) not in {"ma mh", "ma mon", "ma hoc phan"}:
                    last_subject_code = candidate_code

            if not last_group or not last_capacity:
                continue

            day = 8 if _key(row.iloc[c_day]) in {"cn", "chu nhat"} else _as_int(row.iloc[c_day])
            start_period = _as_int(row.iloc[c_start])
            if not day or not start_period:
                continue

            periods = _as_int(row.iloc[c_num]) if c_num is not None else 1
            periods = periods or 1

            if not 2 <= day <= 8 or start_period < 1 or periods < 1 or start_period + periods > 14:
                raise ValueError(f"TKB dòng {idx+1} nằm ngoài thứ 2 đến CN hoặc tiết 1–13.")
            item = groups.setdefault(last_group, {
                "learning_mode": last_mode,
                "active": last_group not in pending,
                "group_code": last_group,
                "capacity": last_capacity,
                "subject_name": last_subject,
                "subject_code": last_subject_code,
                "schedules": [],
            })
            if item["learning_mode"] != last_mode or item["capacity"] != last_capacity:
                raise ValueError(f"Nhóm {last_group} có hình thức hoặc sĩ số không nhất quán.")
            item["capacity"] = last_capacity  # "Số SV" in TKB is the actual capacity.
            if last_subject:
                item["subject_name"] = last_subject
            if last_subject_code:
                item["subject_code"] = last_subject_code

            start_date = None
            end_date = None

            # Ưu tiên 2 cột ngày riêng nếu một mẫu Excel khác có cung cấp.
            try:
                start_date = _to_date(row.iloc[c_from]) if c_from is not None else None
            except Exception:
                start_date = None
            try:
                end_date = _to_date(row.iloc[c_to]) if c_to is not None else None
            except Exception:
                end_date = None

            # Mẫu TKB hiện tại: "Thời gian học" = "dd/mm/yyyy - dd/mm/yyyy".
            if c_time_range is not None and (start_date is None or end_date is None):
                time_text = _norm(row.iloc[c_time_range])
                match = re.search(
                    r"(\d{1,2}/\d{1,2}/\d{2,4})\s*[-–—]\s*(\d{1,2}/\d{1,2}/\d{2,4})",
                    time_text,
                )
                if match:
                    try:
                        start_date = start_date or _to_date(match.group(1))
                        end_date = end_date or _to_date(match.group(2))
                    except Exception:
                        pass

            if last_mode and (not start_date or not end_date or start_date > end_date):
                raise ValueError(f"TKB dòng {idx+1} thiếu hoặc sai ngày học.")
            schedule = {
                "time_label": re.sub(r"\s*\(\*+\)$", "", _norm(row.iloc[c_hours])) if c_hours is not None else "",
                "day_of_week": day,
                "start_period": start_period,
                "number_of_periods": periods,
                "room": _norm(row.iloc[c_room]) if c_room is not None else "",
                "start_date": start_date,
                "end_date": end_date,
            }
            # Avoid duplicated lines caused by repeated printable headers/rows.
            if schedule not in item["schedules"]:
                item["schedules"].append(schedule)

    result = sorted(groups.values(), key=lambda item: item["group_code"])
    if not result:
        raise ValueError("Không tìm thấy TKB có NH/Nhóm + Số SV + Thứ + Tiết BĐ.")
    if any(g["learning_mode"] for g in result) and not all(g["learning_mode"] for g in result):
        raise ValueError("TKB có nhóm thiếu hình thức học.")
    return result

"""Danh sách phẳng (một sheet "Danh sách" hoặc hai sheet Học trực tiếp / Học trực tuyến) – lấy từ ứng dụng TATC 2027 V15."""
from .modes import mode_for, phone_for
from .excel_import import _key, _norm, _student_code_candidate

FIELDS = {
    "student_code": ("ma sinh vien", "ma sv", "mssv", "msv"),
    "full_name": ("ho va ten", "ho ten", "ho va ten sv", "ho dem", "ho va ten dem", "ho"),
    "given": ("ten", "ten sv"),
    "phone": ("sdt", "so dien thoai", "dien thoai"),
    "learning_mode": ("hinh thuc hoc", "hinh thuc", "hinh thuc hoc tap"),
    "cohort": ("khoa", "khoa hoc"),
    "tuition": ("hoc phi", "le phi"),
    "deferral": ("bao luu",),
    "note": ("ghi chu",),
}


def columns(df):
    for i, row in enumerate(df.iloc[:40].itertuples(index=False, name=None)):
        keys = [_key(x).rstrip(":").strip() for x in row]
        cols = {field: keys.index(k) for field, names in FIELDS.items() for k in names if k in keys}
        if {"student_code", "full_name"} <= cols.keys():
            # Merged C:D in the Centre's report, while data has two name cells.
            j = cols["full_name"] + 1
            if "given" not in cols and j < len(keys) and not keys[j] and cols.get("cohort") == j + 1:
                cols["given"] = j
            return i, cols
    return None, {}


class Roster(list):
    def __init__(self):
        super().__init__()
        self.warnings = []


def flat_roster(books):
    dedicated = [name for name in books if mode_for(name)]
    candidates = []
    for name in dedicated or list(books):
        header, cols = columns(books[name])
        if not dedicated and not {"phone", "learning_mode"}.intersection(cols):
            continue
        if "phone" not in cols:
            raise ValueError(f"{name} cần các cột MSSV, Họ và tên, SĐT.")
        candidates.append((name, header, cols))
    if not candidates:
        return None
    if not dedicated and len(candidates) > 1:
        raise ValueError("Có nhiều bảng trộn. Hãy dùng một sheet chung có cột Hình thức học.")
    result = Roster()
    seen = {}
    for name, header, cols in candidates:
        implied = mode_for(name)
        for n, values in enumerate(books[name].iloc[header+1:].itertuples(index=False, name=None), header+2):
            row = {field: _norm(values[col]) for field, col in cols.items()}
            if not any(row.values()):
                continue
            loc = f"{name} dòng {n}"
            code = _student_code_candidate(row["student_code"])
            if not code or not code.strip("0"):
                result.warnings.append(f"{loc} bỏ qua vì MSSV không hợp lệ")
                continue
            raw = row.get("learning_mode", "")
            mode = mode_for(raw) if raw else implied
            if not mode:
                raise ValueError(f"{loc} thiếu hoặc sai hình thức học.")
            if implied and mode != implied:
                result.warnings.append(f"{loc} dùng hình thức trong cột vì khác tên sheet")
            full_name = (row["full_name"] + " " + row.get("given", "")).strip()
            if not full_name or len(full_name) > 255:
                raise ValueError(f"{loc} cần kiểm tra họ tên.")
            phone = phone_for(row["phone"])
            if not phone:
                result.warnings.append(f"{loc} cần bổ sung SĐT trước khi đăng nhập")
            student = dict(student_code=code, learning_mode=mode, full_name=full_name, phone=phone)
            for key, limit in (("cohort",50), ("tuition",64), ("deferral",255), ("note",255)):
                if key in row:
                    if len(row[key]) > limit:
                        raise ValueError(f"{loc} có nội dung dài quá {limit} ký tự ở cột {cols[key]+1}.")
                    student[key] = row[key] if row[key] != "0" else ""
            if code in seen:
                prev, origin = seen[code]
                if prev != student:
                    raise ValueError(f"{loc} và {origin} trùng MSSV nhưng khác hình thức hoặc thông tin. Hãy đối soát.")
                result.warnings.append(f"{loc} trùng {origin}, chỉ tính một lần")
                continue
            seen[code] = student, loc
            result.append(student)
    if not result:
        raise ValueError("Không có MSSV hợp lệ trong danh sách đã chọn.")
    return result


def sync_flat(campaign, rows, groups):
    from .models import CampaignStudent, Registration
    from .modes import LearningMode
    from .de_xuat import approved_modes
    agreed, kept = approved_modes(campaign), []      # V17: giữ hình thức học đã duyệt theo đề xuất
    active_modes = {g.learning_mode for g in groups.values()}
    existing = {s.student_code: s for s in campaign.students.select_for_update()}
    registered = set(Registration.objects.filter(student__campaign=campaign).values_list("student_id", flat=True))
    new, edits = [], []
    warnings = list(getattr(rows, "warnings", []))
    fields = ["full_name", "phone", "learning_mode", "cohort", "deferral", "tuition", "note"]
    for row in rows:
        mode, code = row["learning_mode"], row["student_code"]
        if mode not in LearningMode.values or mode not in active_modes:
            raise ValueError(f"Chưa có lớp đang hoạt động cho hình thức {mode}.")
        current = existing.pop(code, None)
        if current is None:
            new.append(CampaignStudent(campaign=campaign, **row))
            continue
        row = dict(row)
        if mode != current.learning_mode and agreed.get(code) == current.learning_mode:
            row["learning_mode"] = mode = current.learning_mode      # file nguồn cũ hơn đề xuất đã duyệt
            kept.append(code)
        if mode != current.learning_mode and current.pk in registered:
            raise ValueError(f"MSSV {code} đã chọn lớp khác hình thức. Hãy xử lý trong mục Sửa sinh viên trước.")
        for key in fields:
            if key in row:
                setattr(current, key, row[key])
        edits.append(current)
    CampaignStudent.objects.bulk_create(new, batch_size=300)
    CampaignStudent.objects.bulk_update(edits, fields, batch_size=200)
    if kept:
        warnings.append(f"Giữ hình thức học đã duyệt theo đề xuất, khác file: {', '.join(kept)}")
    if existing:
        warnings.append(f"Giữ lại {len(existing)} hồ sơ không có trong file. Kiểm tra và xóa thủ công nếu cần.")
    return dict(rows=len(rows), created=len(new), updated=len(edits), removed=0, assigned=0,
                retained=0, warnings=warnings)


def mode_summary(groups, students):
    from django.db.models import Count, Q
    from .modes import LearningMode

    counts = {row["learning_mode"]: row for row in students.values("learning_mode").annotate(
        total=Count("pk"), missing=Count("pk", filter=Q(phone=""))
    )}
    for mode, label in LearningMode.choices:
        active = [g for g in groups if g.active and g.learning_mode == mode]
        totals = counts.get(mode, {})
        total = totals.get("total", 0)
        count = sum(g.registered for g in active)
        capacity = sum(g.capacity for g in active)
        yield dict(mode=mode, label=label, groups=len(active), total=total,
                   missing=totals.get("missing", 0), capacity=capacity,
                   registered=count, waiting=total-count, free=capacity-count,
                   shortage=max(0, total-capacity))

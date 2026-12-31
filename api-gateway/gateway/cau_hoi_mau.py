# -*- coding: utf-8 -*-
"""Câu hỏi bổ sung theo đợt trên form đăng ký: mẫu lấy từ các form MS Forms / Google Forms cũ (đã tối ưu) và hàm gom
câu trả lời từ form gửi lên. Kiểm tra định nghĩa / câu trả lời nằm ở từng service (cau_hoi.py).

Tối ưu so với form cũ:
- Không hỏi lại thông tin đã có trong hồ sơ hoặc đã là trường cố định của phần mềm: MSSV, họ tên, ngày sinh, lớp, khoa,
  email trường, SĐT, môn / khóa học (chọn đợt hoặc thẻ lớp là đã chọn), hình thức, đợt / phần bảo lưu, ngày thi và
  điểm (phần mềm tự tra kết quả).
- Chỉ giữ câu thay đổi theo đợt; câu phụ chỉ hiện khi cần (vd "Họ tên người nhận hộ" khi chọn nhờ nhận hộ).
- Không đưa số CCCD vào mẫu: dữ liệu định danh nhạy cảm, Trung tâm cần thì tự thêm câu hỏi ở đợt đó.
"""
import copy
import json

KENH = ['Group Zalo cộng đồng của Trung tâm NNTH', 'Facebook: Trung tâm Ngoại ngữ - Tin học HUMG',
        'Đoàn thanh niên, Hội sinh viên', 'Tư vấn của Phòng Công tác sinh viên', 'Bạn bè giới thiệu']

THU_VIEN = {
    'hoan_thi': {'nhan': 'Bạn đã đăng ký thi {dot_truoc} nhưng xin hoãn thi hoặc vắng thi?', 'kieu': 'mot',
                 'bat_buoc': False, 'lua_chon': ['Đã xin hoãn thi và được Trung tâm đồng ý', 'Vắng thi (bỏ thi)'],
                 'goi_y': 'Chỉ trả lời nếu đúng trường hợp của bạn. Trường hợp khác gọi 0243 752 5831 (giờ hành chính).'},
    'kenh': {'nhan': 'Bạn biết thông tin đăng ký qua kênh nào?', 'kieu': 'mot', 'bat_buoc': True, 'lua_chon': KENH},
    'email': {'nhan': 'Email thường dùng (nếu khác email trường)', 'kieu': 'email', 'bat_buoc': False,
              'goi_y': 'Để trống nếu dùng email trường.'},
    'thoi_gian': {'nhan': 'Thời gian học mong muốn', 'kieu': 'nhieu', 'bat_buoc': False,
                  'lua_chon': ['Buổi sáng', 'Buổi chiều', 'Buổi tối', 'Cuối tuần']},
    'zalo': {'nhan': 'Tham gia nhóm Zalo lớp', 'kieu': 'mot', 'bat_buoc': True,
             'lua_chon': ['Đã tham gia', 'Chưa tham gia'],
             'goi_y': 'Link nhóm Zalo của đợt: (cán bộ dán link vào đây)'},
    'nhan_cn': {'nhan': 'Bạn nhận chứng nhận thế nào?', 'kieu': 'mot', 'bat_buoc': True,
                'lua_chon': ['Tự nhận tại Trung tâm', 'Nhờ người nhận hộ (mang giấy ủy quyền)']},
    'nguoi_nhan_ho': {'nhan': 'Họ tên người nhận hộ', 'kieu': 'ngan', 'bat_buoc': True,
                      'hien_khi': {'cau': 'nhan_cn', 'gia_tri': 'Nhờ người nhận hộ (mang giấy ủy quyền)'},
                      'goi_y': 'Người nhận hộ mang giấy ủy quyền theo mẫu của Trung tâm.'},
}
TEN_THU_VIEN = {'hoan_thi': 'Xin hoãn / vắng thi đợt trước', 'kenh': 'Kênh biết thông tin', 'email': 'Email thường dùng',
                'thoi_gian': 'Thời gian học mong muốn', 'zalo': 'Nhóm Zalo lớp', 'nhan_cn': 'Cách nhận chứng nhận',
                'nguoi_nhan_ho': 'Người nhận hộ'}

# Mẫu theo form cũ: form nào dùng câu nào
MAU = {
    'thi_cdr': ['hoan_thi'],                          # form MS "Đăng ký kiểm tra CĐR NN, CNTT", câu xin hoãn thi
    'boi_duong': ['kenh', 'email'],                    # form MS "Đăng ký lớp ôn luyện CĐR NN, CNTT"
    'tatcplus': ['zalo'],                              # form MS "Đăng ký học TATCPlus"
    'chung_nhan': ['nhan_cn', 'nguoi_nhan_ho'],        # form Google "Đăng ký chứng nhận Tin học, Ngoại ngữ"
}
GOI_Y_MAU = {
    'thi_cdr': 'Form cũ hỏi MSSV, họ tên, SĐT, môn, đợt và phần bảo lưu – các mục này phần mềm đã có sẵn. Mẫu chỉ thêm câu '
               '"xin hoãn / vắng thi đợt trước" (đổi tên đợt mỗi lần).',
    'boi_duong': 'Form cũ hỏi MSSV, họ tên, SĐT, email, khoa, khóa học, kênh thông tin – phần mềm lấy hồ sơ và thẻ lớp, '
                 'mẫu giữ câu kênh thông tin và email thường dùng (không bắt buộc).',
    'tatcplus': 'Form cũ hỏi MSSV, họ tên, lớp, SĐT, CCCD, email HUMG, hình thức, bảo lưu, nhóm Zalo – phần mềm đã có hồ '
                'sơ, hình thức, bảo lưu; mẫu giữ câu nhóm Zalo (dán link nhóm của đợt). Không hỏi CCCD.',
    'chung_nhan': 'Form cũ hỏi họ tên, MSSV, ngày sinh, SĐT, lớp, loại chứng nhận, ngày thi, tổng điểm – phần mềm lấy hồ '
                  'sơ và tự tra kết quả. Mẫu thêm câu cách nhận chứng nhận (câu người nhận hộ chỉ hiện khi cần).',
}


def mau(ten, dot_truoc=''):
    """Danh sách câu hỏi mẫu (định dạng gửi lên service) cho một loại form."""
    out, ma_theo_khoa = [], {}
    for i, k in enumerate(MAU.get(ten, []), 1):
        c = copy.deepcopy(THU_VIEN[k])
        c['ma'] = f'q{i}'
        ma_theo_khoa[k] = c['ma']
        c['nhan'] = c['nhan'].replace('{dot_truoc}', dot_truoc or 'đợt trước')
        hk = c.pop('hien_khi', None)
        if hk:
            c['hien_khi'] = {'ma': ma_theo_khoa.get(hk['cau'], ''), 'gia_tri': hk['gia_tri']}
        out.append(c)
    return out


def thu_vien(dot_truoc=''):
    """Thư viện câu hỏi để cán bộ thêm từng câu (câu có điều kiện dựa vào câu khác thì không đưa riêng)."""
    out = []
    for k, c in THU_VIEN.items():
        if c.get('hien_khi'):
            continue
        c = copy.deepcopy(c)
        c['nhan'] = c['nhan'].replace('{dot_truoc}', dot_truoc or 'đợt trước')
        out.append({'ten': TEN_THU_VIEN[k], 'cau': c})
    return out


def ngu_canh(ten_mau, hien_tai, so_dang_ky=0, chep_tu=None, dot_truoc=''):
    """Dữ liệu cho modal sửa câu hỏi (templates/admin/_cau_hoi_modal.html, in ra bằng json_script)."""
    return {'cq_hien_tai': hien_tai or [], 'cq_mau': mau(ten_mau, dot_truoc), 'cq_thu_vien': thu_vien(dot_truoc),
            'cq_chep': [x for x in chep_tu or [] if x.get('cau_hoi')], 'cq_goi_y_mau': GOI_Y_MAU.get(ten_mau, ''),
            'cq_so': len(hien_tai or []), 'cq_so_dang_ky': so_dang_ky}


def tra_loi_tu_form(post, cau_hoi=None):
    """Gom câu trả lời từ form sinh viên (ô tên cq_<mã>) thành {mã: chuỗi | danh sách}. Không cần biết trước câu hỏi:
    service tự hiểu một lựa chọn của câu "Chọn nhiều" và bỏ câu không có trong đợt."""
    out = {}
    for k in post:
        if k.startswith('cq_') and len(k) <= 10:
            v = [x for x in post.getlist(k) if x][:20]
            if v:
                out[k[3:]] = v if len(v) > 1 else v[0]
    return out


def json_tu_form(post, ten='cau_hoi'):
    """Danh sách câu hỏi trình sửa gửi lên (ô ẩn dạng JSON). Trả None nếu hỏng để view báo lỗi."""
    try:
        v = json.loads(post.get(ten) or '[]')
    except ValueError:
        return None
    return v if isinstance(v, list) else None

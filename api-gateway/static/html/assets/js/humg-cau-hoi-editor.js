/* Trình sửa "Câu hỏi của đợt" trên form đăng ký (trang quản trị).
   Mỗi khối [data-cq-editor] đọc dữ liệu từ các thẻ <script type="application/json"> bên trong, ghi kết quả vào ô ẩn
   name="cau_hoi" khi gửi form. Kiểm tra chính thức nằm ở service; ở đây chỉ nhắc sớm cho cán bộ. */
(function () {
    'use strict';
    var KIEU = [['ngan', 'Trả lời ngắn'], ['doan', 'Đoạn văn'], ['mot', 'Chọn một'], ['nhieu', 'Chọn nhiều'],
                ['ngay', 'Ngày'], ['so', 'Số'], ['email', 'Email']];
    var TOI_DA = 15;
    // Thông tin đã có trong hồ sơ / trường cố định của form: không cần hỏi lại
    var HO_SO = /^(mã\s*(số\s*)?sinh viên|mssv|họ\s*(và)?\s*tên(?!\s*người)|ngày.{0,12}sinh|lớp(\s|$|\s*\()|khoa(\s|$)|email\s*(humg|trường)|số\s*điện\s*thoại|sđt|số cccd|căn cước)/i;

    function el(tag, attrs, text) {
        var e = document.createElement(tag);
        Object.keys(attrs || {}).forEach(function (k) {
            if (k === 'class') { e.className = attrs[k]; } else { e.setAttribute(k, attrs[k]); }
        });
        if (text !== undefined) { e.textContent = text; }
        return e;
    }
    function docJson(root, sel, macDinh) {
        var t = root.querySelector(sel);
        try { return t ? JSON.parse(t.textContent || 'null') || macDinh : macDinh; } catch (e) { return macDinh; }
    }
    function sao(x) { return JSON.parse(JSON.stringify(x)); }

    function khoiTao(root) {
        var ds = docJson(root, 'script[id$="-cq-hien-tai"]', []);
        var mau = docJson(root, 'script[id$="-cq-mau"]', []);
        var thuVien = docJson(root, 'script[id$="-cq-thu-vien"]', []);
        var chep = docJson(root, 'script[id$="-cq-chep"]', []);
        var list = root.querySelector('[data-cq-list]');
        var dem = root.querySelector('[data-cq-dem]');
        var form = root.closest('form');
        var o = form.querySelector('input[name="cau_hoi"]');
        var thongBao = root.querySelector('[data-cq-loi]');

        function maMoi() {
            var n = 0;
            ds.forEach(function (c) { var m = /^q(\d+)$/.exec(c.ma || ''); if (m) { n = Math.max(n, +m[1]); } });
            return 'q' + (n + 1);
        }
        function them(c) {
            if (ds.length >= TOI_DA) { alert('Tối đa ' + TOI_DA + ' câu hỏi mỗi đợt.'); return; }
            c = sao(c); c.ma = maMoi(); delete c.hien_khi;
            ds.push(c); ve();
            var o2 = list.querySelectorAll('[data-cq-nhan]'); if (o2.length) { o2[o2.length - 1].focus(); }
        }

        function demCau() {
            var bb = ds.filter(function (c) { return c.bat_buoc; }).length;
            dem.textContent = ds.length + '/' + TOI_DA + ' câu · ' + bb + ' bắt buộc' +
                (bb > 5 ? ' – nhiều câu bắt buộc làm sinh viên bỏ dở form, chỉ bắt buộc câu Trung tâm thật sự cần.' : '');
        }

        function ve() {
            var a = document.activeElement, giu = a && a.dataset ? a.dataset.cqF : null;
            list.textContent = '';
            if (!ds.length) {
                list.appendChild(el('div', {'class': 'text-muted small border rounded-3 p-3 text-center'},
                    'Đợt này chưa có câu hỏi bổ sung – form chỉ gồm các mục cố định. Bấm "Dùng mẫu form cũ" hoặc thêm câu hỏi.'));
            }
            ds.forEach(function (c, i) { list.appendChild(veCau(c, i)); });
            demCau();
            var f = giu && list.querySelector('[data-cq-f="' + giu + '"]');
            if (f) { f.focus(); }
        }

        function veCau(c, i) {
            var id = 'cq-' + Math.random().toString(36).slice(2, 8);
            var card = el('div', {'class': 'border rounded-3 p-2 p-md-3 mb-2 bg-body', 'data-cq-cau': ''});
            var h = el('div', {'class': 'd-flex flex-wrap gap-2 align-items-start'});
            h.appendChild(el('span', {'class': 'badge text-bg-light border mt-2'}, 'Câu ' + (i + 1)));
            var wN = el('div', {'class': 'flex-grow-1', style: 'min-width:240px'});
            var lb = el('label', {'class': 'visually-hidden', 'for': id + '-n'}, 'Nội dung câu hỏi ' + (i + 1));
            var nhan = el('input', {'class': 'form-control', id: id + '-n', maxlength: '300', 'data-cq-nhan': '',
                                     'data-cq-f': i + '-n', placeholder: 'Nội dung câu hỏi'});
            nhan.value = c.nhan || '';
            var canh = el('div', {'class': 'form-text text-warning-emphasis', hidden: ''});
            function kiemHoSo() {
                var trung = HO_SO.test((nhan.value || '').trim());
                canh.hidden = !trung;
                canh.textContent = trung ? 'Thông tin này đã có trong hồ sơ hoặc là mục cố định của form – không cần hỏi lại.' : '';
            }
            nhan.addEventListener('input', function () { c.nhan = nhan.value; kiemHoSo(); });
            wN.appendChild(lb); wN.appendChild(nhan); wN.appendChild(canh); kiemHoSo();
            h.appendChild(wN);
            var sel = el('select', {'class': 'form-select', style: 'width:auto', 'data-cq-f': i + '-k',
                                     'aria-label': 'Kiểu trả lời câu ' + (i + 1)});
            KIEU.forEach(function (k) { var op = el('option', {value: k[0]}, k[1]); if ((c.kieu || 'ngan') === k[0]) { op.selected = true; } sel.appendChild(op); });
            sel.addEventListener('change', function () { c.kieu = sel.value; ve(); });
            h.appendChild(sel);
            var wB = el('div', {'class': 'form-check mt-2'});
            var bb = el('input', {'class': 'form-check-input', type: 'checkbox', id: id + '-b', 'data-cq-f': i + '-b'});
            bb.checked = !!c.bat_buoc;
            bb.addEventListener('change', function () { c.bat_buoc = bb.checked; demCau(); });
            wB.appendChild(bb); wB.appendChild(el('label', {'class': 'form-check-label', 'for': id + '-b'}, 'Bắt buộc'));
            h.appendChild(wB);
            var nut = el('div', {'class': 'btn-group btn-group-sm', role: 'group', 'aria-label': 'Sắp xếp câu ' + (i + 1)});
            [['↑', 'Đưa lên', -1], ['↓', 'Đưa xuống', 1]].forEach(function (b) {
                var x = el('button', {type: 'button', 'class': 'btn btn-outline-secondary', title: b[1], 'aria-label': b[1] + ' câu ' + (i + 1)}, b[0]);
                var j = i + b[2];
                x.disabled = j < 0 || j >= ds.length;
                x.addEventListener('click', function () { var t = ds[i]; ds[i] = ds[j]; ds[j] = t; ve(); });
                nut.appendChild(x);
            });
            var xoa = el('button', {type: 'button', 'class': 'btn btn-outline-danger', title: 'Xoá câu', 'aria-label': 'Xoá câu ' + (i + 1)}, '✕');
            xoa.addEventListener('click', function () { ds.splice(i, 1); ve(); });
            nut.appendChild(xoa);
            h.appendChild(nut);
            card.appendChild(h);

            var r2 = el('div', {'class': 'row g-2 mt-1'});
            if (c.kieu === 'mot' || c.kieu === 'nhieu') {
                var wL = el('div', {'class': 'col-md-6'});
                wL.appendChild(el('label', {'class': 'form-label small mb-1', 'for': id + '-l'}, 'Các lựa chọn (mỗi dòng một lựa chọn)'));
                var ta = el('textarea', {'class': 'form-control form-control-sm', id: id + '-l', rows: '3', 'data-cq-f': i + '-l'});
                ta.value = (c.lua_chon || []).join('\n');
                ta.addEventListener('input', function () {
                    c.lua_chon = ta.value.split('\n').map(function (s) { return s.trim(); }).filter(Boolean);
                });
                ta.addEventListener('change', function () { setTimeout(ve, 0); });   // cập nhật ô "Hiện câu này khi" bên dưới
                wL.appendChild(ta); r2.appendChild(wL);
            }
            var wG = el('div', {'class': 'col-md-6'});
            wG.appendChild(el('label', {'class': 'form-label small mb-1', 'for': id + '-g'}, 'Gợi ý dưới câu hỏi (không bắt buộc)'));
            var gy = el('input', {'class': 'form-control form-control-sm', id: id + '-g', maxlength: '300', 'data-cq-f': i + '-g',
                                   placeholder: 'VD: link nhóm Zalo, cách ghi…'});
            gy.value = c.goi_y || '';
            gy.addEventListener('input', function () { c.goi_y = gy.value; });
            wG.appendChild(gy); r2.appendChild(wG);
            // Chỉ hỏi khi một câu "Chọn một" phía trên được chọn giá trị nào đó
            var truoc = ds.slice(0, i).filter(function (x) { return x.kieu === 'mot' && (x.lua_chon || []).length; });
            if (truoc.length) {
                var wH = el('div', {'class': 'col-md-6'});
                wH.appendChild(el('label', {'class': 'form-label small mb-1', 'for': id + '-h'}, 'Hiện câu này khi'));
                var sh = el('select', {'class': 'form-select form-select-sm', id: id + '-h', 'data-cq-f': i + '-h'});
                sh.appendChild(el('option', {value: ''}, 'Luôn hiện'));
                truoc.forEach(function (x) {
                    var so = ds.indexOf(x) + 1;
                    x.lua_chon.forEach(function (lc) {
                        var op = el('option', {value: x.ma + '\u0001' + lc}, 'Câu ' + so + ' chọn "' + lc + '"');
                        if (c.hien_khi && c.hien_khi.ma === x.ma && c.hien_khi.gia_tri === lc) { op.selected = true; }
                        sh.appendChild(op);
                    });
                });
                sh.addEventListener('change', function () {
                    var p = sh.value.split('\u0001');
                    c.hien_khi = sh.value ? {ma: p[0], gia_tri: p[1]} : null;
                });
                wH.appendChild(sh); r2.appendChild(wH);
            } else { c.hien_khi = null; }
            card.appendChild(r2);
            return card;
        }

        root.querySelector('[data-cq-them]').addEventListener('click', function () {
            them({nhan: '', kieu: 'ngan', bat_buoc: false, lua_chon: [], goi_y: ''});
        });
        var tv = root.querySelector('[data-cq-thu-vien-list]');
        thuVien.forEach(function (x) {
            var li = el('li'); var b = el('button', {type: 'button', 'class': 'dropdown-item'}, x.ten);
            b.addEventListener('click', function () { them(x.cau); });
            li.appendChild(b); tv.appendChild(li);
        });
        root.querySelector('[data-cq-dung-mau]').addEventListener('click', function () {
            if (ds.length && !confirm('Thay toàn bộ câu hỏi hiện tại bằng mẫu theo form cũ?')) { return; }
            ds = sao(mau); ve();
        });
        var sc = root.querySelector('[data-cq-chep-chon]');
        if (sc) {
            chep.forEach(function (x, k) { sc.appendChild(el('option', {value: String(k)}, x.ten + ' (' + x.cau_hoi.length + ' câu)')); });
            sc.addEventListener('change', function () {
                var x = chep[+sc.value]; sc.value = '';
                if (!x) { return; }
                if (ds.length && !confirm('Thay câu hỏi hiện tại bằng câu hỏi của "' + x.ten + '"?')) { return; }
                ds = sao(x.cau_hoi); ve();
            });
        }
        form.addEventListener('submit', function (ev) {
            var loi = '';
            ds.forEach(function (c, i) {
                c.nhan = (c.nhan || '').trim();
                if (!c.nhan && !loi) { loi = 'Câu ' + (i + 1) + ' chưa có nội dung.'; }
                if ((c.kieu === 'mot' || c.kieu === 'nhieu') && (c.lua_chon || []).length < 2 && !loi) {
                    loi = 'Câu ' + (i + 1) + ' cần ít nhất 2 lựa chọn.';
                }
                if (c.kieu !== 'mot' && c.kieu !== 'nhieu') { c.lua_chon = []; }
                if (c.hien_khi) {                       // điều kiện trỏ tới câu đã xoá / lựa chọn đã đổi: bỏ
                    var g = ds.slice(0, i).filter(function (x) { return x.ma === c.hien_khi.ma; })[0];
                    if (!g || g.kieu !== 'mot' || (g.lua_chon || []).indexOf(c.hien_khi.gia_tri) < 0) { c.hien_khi = null; }
                }
            });
            if (loi) { ev.preventDefault(); thongBao.textContent = loi; thongBao.hidden = false; return; }
            o.value = JSON.stringify(ds);
        });
        ve();
    }

    document.addEventListener('DOMContentLoaded', function () {
        document.querySelectorAll('[data-cq-editor]').forEach(khoiTao);
    });
}());

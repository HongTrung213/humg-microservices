/* Câu hỏi bổ sung trên form đăng ký (Cổng sinh viên): câu phụ chỉ hiện khi câu "Chọn một" phía trên được chọn đúng
   giá trị; câu ẩn bị tắt để không chặn gửi form. Câu "Chọn nhiều" bắt buộc: phải tick ít nhất một ô. */
(function () {
    'use strict';
    function capNhat(form) {
        form.querySelectorAll('[data-cq-hien-ma]').forEach(function (k) {
            var chon = form.querySelector('input[name="cq_' + k.dataset.cqHienMa + '"]:checked');
            var hien = !!chon && chon.value === k.dataset.cqHienGt && !chon.disabled;
            k.hidden = !hien;
            k.querySelectorAll('input, select, textarea').forEach(function (x) { x.disabled = !hien; });
        });
    }
    document.addEventListener('DOMContentLoaded', function () {
        document.querySelectorAll('form').forEach(function (form) {
            if (!form.querySelector('[data-cq]')) { return; }
            form.addEventListener('change', function (ev) {
                if (ev.target.name && ev.target.name.indexOf('cq_') === 0) { capNhat(form); }
            });
            form.addEventListener('submit', function (ev) {
                var thieu = null;
                form.querySelectorAll('[data-cq-nhieu-bat-buoc]').forEach(function (g) {
                    if (thieu || g.closest('[hidden]')) { return; }
                    if (!g.querySelector('input:checked')) { thieu = g; }
                });
                if (thieu) {
                    ev.preventDefault();
                    thieu.querySelector('[data-cq-thieu]').hidden = false;
                    var o = thieu.querySelector('input'); if (o) { o.focus(); }
                }
            });
            capNhat(form);
        });
    });
}());

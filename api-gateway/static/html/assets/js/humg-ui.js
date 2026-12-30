/* =====================================================
   HUMG UI — dùng chung cho trang quản trị và cổng sinh viên
   - Menu mobile cổng sinh viên
   - Chế độ sáng/tối (cổng sinh viên)
   - Bảng tự cuộn ngang trên màn hình nhỏ
   - Tự ẩn thông báo thành công
   ===================================================== */
(function () {
    'use strict';

    var THEME_KEY = 'humg-theme';
    var root = document.documentElement;

    function storageGet(key) {
        try { return window.localStorage.getItem(key); } catch (e) { return null; }
    }

    function storageSet(key, value) {
        try { window.localStorage.setItem(key, value); } catch (e) { /* bỏ qua */ }
    }

    /* ---------- Theme (chỉ cổng sinh viên) ---------- */
    function applyTheme(theme) {
        root.setAttribute('data-theme', theme === 'dark' ? 'dark' : 'light');
        document.querySelectorAll('[data-theme-icon]').forEach(function (icon) {
            icon.classList.toggle('fa-moon', theme !== 'dark');
            icon.classList.toggle('fa-sun', theme === 'dark');
        });
    }

    function initTheme() {
        if (!document.body.classList.contains('humg-student')) { return; }
        applyTheme(storageGet(THEME_KEY) || 'light');
        document.querySelectorAll('[data-theme-toggle]').forEach(function (btn) {
            btn.addEventListener('click', function () {
                var next = root.getAttribute('data-theme') === 'dark' ? 'light' : 'dark';
                storageSet(THEME_KEY, next);
                applyTheme(next);
            });
        });
    }

    /* ---------- Menu mobile cổng sinh viên ---------- */
    function initStudentMenu() {
        var toggle = document.querySelector('[data-student-menu-toggle]');
        var menu = document.querySelector('[data-student-menu]');
        if (!toggle || !menu) { return; }

        function setOpen(open) {
            menu.classList.toggle('open', open);
            toggle.setAttribute('aria-expanded', open ? 'true' : 'false');
            toggle.setAttribute('aria-label', open ? 'Đóng menu' : 'Mở menu');
        }

        toggle.addEventListener('click', function (e) {
            e.stopPropagation();
            setOpen(!menu.classList.contains('open'));
        });

        document.addEventListener('click', function (e) {
            if (menu.classList.contains('open') && !menu.contains(e.target)) { setOpen(false); }
        });

        document.addEventListener('keydown', function (e) {
            if (e.key === 'Escape' && menu.classList.contains('open')) {
                setOpen(false);
                toggle.focus();
            }
        });

        window.addEventListener('resize', function () {
            if (window.innerWidth >= 992) { setOpen(false); }
        });
    }

    /* ---------- Menu off-canvas trang quản trị: đóng bằng phím Esc ---------- */
    function initAdminMenu() {
        if (!document.body.classList.contains('humg-admin')) { return; }
        document.addEventListener('keydown', function (e) {
            if (e.key === 'Escape' && root.classList.contains('menu-opened')) {
                root.classList.remove('menu-opened');
                document.querySelectorAll('.sidebar-overlay').forEach(function (el) { el.classList.remove('opened'); });
            }
        });
    }

    /* ---------- Bảng responsive ---------- */
    function initTables() {
        document.querySelectorAll('.humg-admin table.table, .humg-student table.table').forEach(function (table) {
            var wrapper = table.parentElement;
            if (!wrapper.classList.contains('table-responsive')) {
                var div = document.createElement('div');
                div.className = 'table-responsive';
                wrapper.insertBefore(div, table);
                div.appendChild(table);
                wrapper = div;
            }
            var headRow = table.querySelector('thead tr') || table.querySelector('tr');
            var cols = headRow ? headRow.children.length : 0;
            if (cols) {
                var min = Math.max(cols <= 3 ? 0 : 560, Math.min(1100, cols * 115));
                table.style.setProperty('--table-min', min + 'px');
            }
        });
    }

    /* ---------- Tự ẩn thông báo thành công / thông tin ---------- */
    function initAlerts() {
        document.querySelectorAll('.app-messages .alert-success, .app-messages .alert-info').forEach(function (alert) {
            window.setTimeout(function () {
                if (window.bootstrap && window.bootstrap.Alert) {
                    window.bootstrap.Alert.getOrCreateInstance(alert).close();
                } else {
                    alert.remove();
                }
            }, 6000);
        });
    }

    // Áp dụng theme sớm để tránh nháy màu
    if (document.body && document.body.classList.contains('humg-student')) {
        applyTheme(storageGet(THEME_KEY) || 'light');
    }

    document.addEventListener('DOMContentLoaded', function () {
        initTheme();
        initStudentMenu();
        initAdminMenu();
        initTables();
        initAlerts();
    });
})();

/* Điện thoại: đang gõ chữ thì ẩn thanh điều hướng dưới (CSS: body.dang-go). */
(function () {
    var hep = window.matchMedia ? window.matchMedia('(max-width: 767.98px)') : null;
    function laOGo(el) {
        if (!el || !el.tagName) return false;
        var t = el.tagName.toLowerCase();
        if (t === 'textarea' || t === 'select' || el.isContentEditable) return true;
        if (t !== 'input') return false;
        return ['checkbox', 'radio', 'button', 'submit', 'reset', 'file', 'range', 'color', 'hidden', 'image'].indexOf((el.type || '').toLowerCase()) < 0;
    }
    document.addEventListener('focusin', function (e) {
        if (hep && hep.matches && laOGo(e.target) && document.body.classList.contains('humg-student')) document.body.classList.add('dang-go');
    });
    document.addEventListener('focusout', function () {
        setTimeout(function () { if (!laOGo(document.activeElement)) document.body.classList.remove('dang-go'); }, 100);
    });
})();

/* Bảng cuộn ngang: khi bảng rộng hơn khung, cho phép dùng bàn phím (Tab rồi phím mũi tên) để cuộn. */
(function () {
    function capNhat() {
        document.querySelectorAll('.table-responsive').forEach(function (w) {
            var cuon = w.scrollWidth > w.clientWidth + 1;
            if (cuon && !w.hasAttribute('tabindex')) {
                w.setAttribute('tabindex', '0');
                w.setAttribute('role', 'region');
                var cap = w.querySelector('caption');
                var tieuDe = cap ? cap.textContent.trim() : 'Bảng dữ liệu';
                w.setAttribute('aria-label', tieuDe + ' (cuộn ngang để xem thêm)');
                w.dataset.tcScroll = '1';
            } else if (!cuon && w.dataset.tcScroll === '1') {
                w.removeAttribute('tabindex'); w.removeAttribute('role'); w.removeAttribute('aria-label');
                delete w.dataset.tcScroll;
            }
        });
    }
    var hen;
    function hoan() { clearTimeout(hen); hen = setTimeout(capNhat, 150); }
    window.addEventListener('load', capNhat);
    window.addEventListener('resize', hoan);
})();

/* Bảng dạng thẻ trên điện thoại (.table-cards): gắn nhãn cột vào từng ô để CSS hiển thị
   "Nhãn: giá trị" khi màn hình hẹp. Cột có th[data-card="title"] làm tiêu đề thẻ. */
(function () {
    function ganNhan(table) {
        var ths = table.querySelectorAll('thead th');
        if (!ths.length) return;
        var nhan = [], tieuDe = -1;
        ths.forEach(function (th, i) {
            var t = (th.textContent || '').trim();
            if (!t && th.querySelector('input[type="checkbox"]')) t = 'Chọn';
            nhan.push(t);
            if (th.getAttribute('data-card') === 'title') tieuDe = i;
        });
        table.querySelectorAll('tbody tr').forEach(function (tr) {
            var tds = tr.children;
            if (tds.length === 1) { tr.classList.add('tc-empty'); return; }
            for (var i = 0; i < tds.length; i++) {
                if (!tds[i].hasAttribute('data-label')) tds[i].setAttribute('data-label', nhan[i] || '');
                if (i === tieuDe) tds[i].classList.add('tc-title');
                else if (tds[i].childNodes.length > 1 && !tds[i].querySelector(':scope > .tc-val')) {
                    // gom nội dung ô vào một khối để trên điện thoại nằm gọn bên phải nhãn
                    var w = document.createElement('div');
                    w.className = 'tc-val';
                    while (tds[i].firstChild) w.appendChild(tds[i].firstChild);
                    tds[i].appendChild(w);
                }
            }
        });
    }
    function chay() { document.querySelectorAll('table.table-cards').forEach(ganNhan); }
    if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', chay); else chay();
})();

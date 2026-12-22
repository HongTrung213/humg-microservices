/* Trình xem PDF nhúng trong bài viết / văn bản (pdf.js, không cần plugin, chạy cả trên điện thoại).
   Mỗi khối <section class="pdfv" data-src="..."> được vẽ từng trang khi cuộn tới (lazy), vừa khít chiều ngang,
   có phóng to / thu nhỏ và số trang. Khối có data-thu-gon chỉ tải khi người xem bấm "Xem nội dung". */
(function () {
    'use strict';
    var script = document.currentScript;
    var viewers = document.querySelectorAll('.pdfv');
    if (!viewers.length) return;
    var BASE = (script && script.getAttribute('data-pdfjs')) || '/static/vendor/pdfjs/';
    var ZOOM = [0.6, 0.8, 1, 1.25, 1.5, 2, 2.5];
    var libPromise = null;

    function loadLib() {
        if (window.pdfjsLib) return Promise.resolve(window.pdfjsLib);
        if (libPromise) return libPromise;
        libPromise = new Promise(function (resolve, reject) {
            var s = document.createElement('script');
            s.src = BASE + 'pdf.min.js';
            s.onload = function () {
                if (!window.pdfjsLib) { reject(new Error('pdfjs')); return; }
                window.pdfjsLib.GlobalWorkerOptions.workerSrc = BASE + 'pdf.worker.min.js';
                resolve(window.pdfjsLib);
            };
            s.onerror = function () { reject(new Error('pdfjs')); };
            document.head.appendChild(s);
        });
        return libPromise;
    }

    function Viewer(el) {
        this.el = el;
        this.src = el.getAttribute('data-src');
        this.body = el.querySelector('.pdfv-body');
        this.status = el.querySelector('.pdfv-status');
        this.btnOpen = el.querySelector('.pdfv-open');
        this.elTrang = el.querySelector('[data-trang]');
        this.elTong = el.querySelector('[data-tong]');
        this.zoomIdx = 2;
        this.pages = [];
        this.width = 0;
        var self = this;
        el.querySelectorAll('[data-zoom]').forEach(function (b) {
            b.addEventListener('click', function () { self.zoom(parseInt(b.getAttribute('data-zoom'), 10)); });
        });
        if (el.hasAttribute('data-thu-gon')) {
            this.status.hidden = true;
            this.btnOpen.hidden = false;
            this.body.classList.add('is-collapsed');
            this.btnOpen.addEventListener('click', function () {
                self.btnOpen.hidden = true; self.status.hidden = false; self.body.classList.remove('is-collapsed'); self.start();
            });
        } else {
            this.start();
        }
    }

    Viewer.prototype.fail = function (msg) {
        this.status.hidden = false;
        this.status.innerHTML = '<i class="fa-solid fa-triangle-exclamation"></i> ';
        this.status.appendChild(document.createTextNode(msg || 'Không hiển thị được nội dung PDF trên trình duyệt này. Bấm “Tải về” để xem.'));
    };

    Viewer.prototype.start = function () {
        var self = this;
        loadLib().then(function (lib) {
            return lib.getDocument({ url: self.src, withCredentials: true, isEvalSupported: false }).promise;
        }).then(function (doc) {
            self.doc = doc;
            self.elTong.textContent = doc.numPages;
            return doc.getPage(1);
        }).then(function (p1) {
            var vp = p1.getViewport({ scale: 1 });
            self.ratio = vp.height / vp.width;
            self.baseWidth = vp.width;
            self.status.hidden = true;
            self.build();
        }).catch(function (e) {
            self.fail(e && e.name === 'PasswordException' ? 'Tệp PDF có mật khẩu – hãy tải về để xem.' : null);
        });
    };

    Viewer.prototype.build = function () {
        var self = this;
        this.width = this.body.clientWidth - 24;
        this.io = new IntersectionObserver(function (entries) {
            entries.forEach(function (en) { if (en.isIntersecting) self.render(+en.target.getAttribute('data-p')); });
        }, { root: this.body, rootMargin: '800px 0px' });
        var tiLe = {};
        this.ioPage = new IntersectionObserver(function (entries) {
            entries.forEach(function (en) { tiLe[en.target.getAttribute('data-p')] = en.isIntersecting ? en.intersectionRatio : 0; });
            var tot = null, max = 0;
            Object.keys(tiLe).forEach(function (k) { if (tiLe[k] > max) { max = tiLe[k]; tot = k; } });
            if (tot) self.elTrang.textContent = tot;
        }, { root: this.body, threshold: [0, 0.25, 0.5, 0.75, 1] });
        for (var i = 1; i <= this.doc.numPages; i++) {
            var wrap = document.createElement('div');
            wrap.className = 'pdfv-page-wrap';
            wrap.setAttribute('data-p', i);
            wrap.setAttribute('role', 'img');
            wrap.setAttribute('aria-label', 'Trang ' + i + ' / ' + this.doc.numPages);
            this.body.appendChild(wrap);
            this.pages[i] = { wrap: wrap, done: false, ratio: this.ratio };
            this.io.observe(wrap);
            this.ioPage.observe(wrap);
        }
        this.layout();
        this.elTrang.textContent = '1';
        var t = null;
        window.addEventListener('resize', function () {
            clearTimeout(t);
            t = setTimeout(function () {
                var w = self.body.clientWidth - 24;
                if (Math.abs(w - self.width) > 8) { self.width = w; self.rerender(); }
            }, 250);
        });
    };

    Viewer.prototype.pageWidth = function () { return Math.max(200, this.width * ZOOM[this.zoomIdx]); };

    Viewer.prototype.layout = function () {
        var w = this.pageWidth();
        for (var i = 1; i < this.pages.length; i++) {
            var p = this.pages[i];
            p.wrap.style.width = w + 'px';
            p.wrap.style.height = Math.round(w * p.ratio) + 'px';
        }
    };

    Viewer.prototype.render = function (n) {
        var self = this, p = this.pages[n];
        if (!p || p.done || p.busy) return;
        p.busy = true;
        this.doc.getPage(n).then(function (page) {
            var vp1 = page.getViewport({ scale: 1 });
            p.ratio = vp1.height / vp1.width;
            var cssW = self.pageWidth(), scale = cssW / vp1.width;
            var dpr = Math.min(window.devicePixelRatio || 1, 2);
            var vp = page.getViewport({ scale: scale * dpr });
            var canvas = document.createElement('canvas');
            canvas.width = Math.floor(vp.width);
            canvas.height = Math.floor(vp.height);
            canvas.style.width = cssW + 'px';
            canvas.style.height = Math.round(cssW * p.ratio) + 'px';
            p.wrap.style.height = Math.round(cssW * p.ratio) + 'px';
            return page.render({ canvasContext: canvas.getContext('2d'), viewport: vp }).promise.then(function () {
                p.wrap.textContent = '';
                p.wrap.appendChild(canvas);
                p.done = true; p.busy = false;
            });
        }).catch(function () { p.busy = false; });
    };

    Viewer.prototype.rerender = function () {
        if (!this.doc) return;
        for (var i = 1; i < this.pages.length; i++) {
            var p = this.pages[i];
            p.done = false; p.wrap.textContent = '';
            this.io.unobserve(p.wrap); this.io.observe(p.wrap);
        }
        this.layout();
    };

    Viewer.prototype.zoom = function (d) {
        var i = Math.min(ZOOM.length - 1, Math.max(0, this.zoomIdx + d));
        if (i === this.zoomIdx || !this.doc) return;
        var b = this.body, rel = b.scrollTop / Math.max(1, b.scrollHeight);
        this.zoomIdx = i;
        this.rerender();
        b.scrollTop = rel * b.scrollHeight;
    };

    viewers.forEach(function (el) { new Viewer(el); });
})();

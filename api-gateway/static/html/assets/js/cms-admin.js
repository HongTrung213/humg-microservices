/* CMS – trang quản trị: trình soạn thảo (CKEditor 4, tải ảnh lên máy chủ), chọn nhiều tệp đính kèm
   (kéo-thả, kiểm tra loại / dung lượng), sửa / xoá tệp đã có bằng AJAX. Dùng chung cho bài viết và văn bản. */
(function (w) {
    'use strict';
    var DUOI = ['pdf', 'doc', 'docx', 'xls', 'xlsx', 'ppt', 'pptx', 'odt', 'ods', 'odp', 'jpg', 'jpeg', 'png', 'gif',
        'webp', 'zip', 'rar', '7z', 'txt', 'csv', 'mp3', 'mp4'];
    var MAX_MB = 20;

    function csrfToken(form) {
        var el = (form || document).querySelector('[name=csrfmiddlewaretoken]');
        return el ? el.value : '';
    }

    function kichThuoc(n) {
        return n < 1048576 ? Math.max(1, Math.round(n / 1024)) + ' KB' : (n / 1048576).toFixed(1).replace('.', ',') + ' MB';
    }

    function initEditor(id, uploadUrl, csrf, height) {
        if (!w.CKEDITOR) return null;
        var editor = w.CKEDITOR.replace(id, {
            versionCheck: false, language: 'vi', height: height || 520, allowedContent: true,
            removePlugins: 'scayt,wsc,exportpdf', extraPlugins: 'uploadimage',
            uploadUrl: uploadUrl, filebrowserImageUploadUrl: uploadUrl, filebrowserUploadMethod: 'xhr',
            image_previewText: ' ',
            toolbar: [
                { name: 'clipboard', items: ['Undo', 'Redo', '-', 'PasteText', 'PasteFromWord'] },
                { name: 'styles', items: ['Format', 'Font', 'FontSize'] },
                { name: 'basicstyles', items: ['Bold', 'Italic', 'Underline', 'Strike', 'Subscript', 'Superscript', '-', 'TextColor', 'BGColor', '-', 'RemoveFormat'] },
                '/',
                { name: 'paragraph', items: ['NumberedList', 'BulletedList', '-', 'Outdent', 'Indent', '-', 'Blockquote', '-', 'JustifyLeft', 'JustifyCenter', 'JustifyRight', 'JustifyBlock'] },
                { name: 'links', items: ['Link', 'Unlink'] },
                { name: 'insert', items: ['Image', 'Table', 'HorizontalRule', 'SpecialChar', 'Iframe'] },
                { name: 'tools', items: ['Find', 'Replace', '-', 'Maximize', 'ShowBlocks', 'Source'] }
            ],
            fontSize_defaultLabel: '14px', font_defaultLabel: 'Arial',
            enterMode: w.CKEDITOR.ENTER_P, shiftEnterMode: w.CKEDITOR.ENTER_BR
        });
        // Django cần CSRF token cho yêu cầu tải ảnh (dán / kéo-thả / thẻ "Tải lên")
        editor.on('fileUploadRequest', function (evt) {
            evt.data.fileLoader.xhr.setRequestHeader('X-CSRFToken', csrf);
        });
        return editor;
    }

    function initTep(csrf) {
        var card = document.getElementById('tepCard');
        if (!card) return;
        var maxTep = parseInt(card.getAttribute('data-max') || '20', 10);
        var input = document.getElementById('tepMoi'), dz = document.getElementById('dropzone'),
            dsChon = document.getElementById('tepChon'), loi = document.getElementById('tepLoi'), chon = [];

        function dongBo() {
            if (w.DataTransfer) {
                var dt = new DataTransfer();
                chon.forEach(function (f) { dt.items.add(f); });
                input.files = dt.files;
            }
            dsChon.textContent = '';
            chon.forEach(function (f, i) {
                var li = document.createElement('li');
                li.innerHTML = '<i class="fa-solid fa-file-arrow-up cms-file-ic" aria-hidden="true"></i>' +
                    '<div class="cms-file-main"><span class="cms-file-name"></span><span class="cms-file-meta"></span></div>';
                li.querySelector('.cms-file-name').textContent = f.name;
                li.querySelector('.cms-file-meta').textContent = kichThuoc(f.size) + ' · sẽ tải lên khi lưu';
                var b = document.createElement('button');
                b.type = 'button'; b.className = 'btn btn-outline-secondary btn-sm';
                b.setAttribute('aria-label', 'Bỏ chọn ' + f.name); b.innerHTML = '<i class="feather-x"></i>';
                b.addEventListener('click', function () { chon.splice(i, 1); dongBo(); });
                var act = document.createElement('div'); act.className = 'cms-file-actions'; act.appendChild(b);
                li.appendChild(act);
                dsChon.appendChild(li);
            });
        }

        function them(files) {
            var bao = [];
            Array.prototype.forEach.call(files, function (f) {
                var duoi = (f.name.split('.').pop() || '').toLowerCase();
                if (DUOI.indexOf(duoi) < 0) { bao.push(f.name + ': loại tệp không được hỗ trợ'); return; }
                if (f.size > MAX_MB * 1048576) { bao.push(f.name + ': vượt ' + MAX_MB + ' MB'); return; }
                if (chon.length >= maxTep) { bao.push(f.name + ': quá ' + maxTep + ' tệp mỗi lần'); return; }
                if (!chon.some(function (c) { return c.name === f.name && c.size === f.size; })) chon.push(f);
            });
            loi.textContent = bao.join(' · ');
            dongBo();
        }

        input.addEventListener('change', function () { them(Array.prototype.slice.call(input.files)); });
        ['dragenter', 'dragover'].forEach(function (ev) {
            dz.addEventListener(ev, function (e) { e.preventDefault(); dz.classList.add('is-over'); });
        });
        ['dragleave', 'drop'].forEach(function (ev) {
            dz.addEventListener(ev, function (e) { e.preventDefault(); dz.classList.remove('is-over'); });
        });
        dz.addEventListener('drop', function (e) { them(e.dataTransfer.files); });

        function goi(url, data) {
            var fd = new FormData();
            Object.keys(data || {}).forEach(function (k) { fd.append(k, data[k]); });
            return fetch(url, { method: 'POST', body: fd, credentials: 'same-origin', headers: { 'X-CSRFToken': csrf } })
                .then(function (r) {
                    return r.json().then(function (j) { if (!r.ok || !j.ok) throw new Error(j.loi || 'Có lỗi xảy ra'); return j; });
                });
        }

        var urlSua = card.getAttribute('data-url-sua'), urlXoa = card.getAttribute('data-url-xoa');
        var demEl = card.querySelector('[data-dem-tep]');
        card.querySelectorAll('#tepHienCo li').forEach(function (li) {
            var id = li.getAttribute('data-id');
            var sua = urlSua.replace('/0/', '/' + id + '/'), xoa = urlXoa.replace('/0/', '/' + id + '/');
            var pdf = li.querySelector('[data-pdf]');
            if (pdf) pdf.addEventListener('change', function () {
                goi(sua, { hien_thi_pdf: pdf.checked ? '1' : '0' }).catch(function (e) { pdf.checked = !pdf.checked; alert(e.message); });
            });
            li.querySelector('[data-doi-ten]').addEventListener('click', function () {
                var el = li.querySelector('[data-ten]'), moi = prompt('Tên hiển thị của tệp:', el.textContent);
                if (moi && moi.trim() && moi.trim() !== el.textContent) {
                    goi(sua, { ten_goc: moi.trim() }).then(function (j) { el.textContent = j.tep.ten_goc; })
                        .catch(function (e) { alert(e.message); });
                }
            });
            li.querySelector('[data-xoa]').addEventListener('click', function () {
                if (!confirm('Xoá tệp “' + li.querySelector('[data-ten]').textContent + '” khỏi máy chủ? Không hoàn tác được.')) return;
                goi(xoa).then(function () {
                    li.remove();
                    if (demEl) demEl.textContent = Math.max(0, parseInt(demEl.textContent, 10) - 1);
                }).catch(function (e) { alert(e.message); });
            });
        });
    }

    function initForm(formId, editor, titleId) {
        var form = document.getElementById(formId), td = document.getElementById(titleId);
        form.addEventListener('submit', function (e) {
            if (editor) editor.updateElement();
            if (td && !td.value.trim()) { e.preventDefault(); td.focus(); td.classList.add('is-invalid'); return; }
            form.querySelectorAll('button[type=submit]').forEach(function (b) { setTimeout(function () { b.disabled = true; }, 0); });
        });
    }

    w.HumgCMS = { csrfToken: csrfToken, initEditor: initEditor, initTep: initTep, initForm: initForm, kichThuoc: kichThuoc };
})(window);

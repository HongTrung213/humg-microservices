"""Đổi mật khẩu bắt buộc (mật khẩu yếu / mật khẩu tạm do quản trị cấp) – dùng chung cho cán bộ và sinh viên."""
from django.contrib import messages
from django.contrib.auth import update_session_auth_hash
from django.contrib.auth.decorators import login_required
from django.contrib.auth.password_validation import password_validators_help_texts
from django.shortcuts import redirect, render

from users.forms import CustomPasswordChangeForm

from .access import CAN_BO, vai_tro
from .audit import ghi_nhat_ky
from .security import dat_co_doi_mat_khau, phai_doi_mat_khau


def _dich_den(request, user):
    from .security import url_an_toan
    mac_dinh = '/admin/dashboard/' if vai_tro(user) in CAN_BO else '/dashboard/'
    nxt = request.POST.get('next') or request.GET.get('next') or ''
    if nxt.startswith('/doi-mat-khau/'):
        return mac_dinh
    return url_an_toan(request, nxt, mac_dinh)


@login_required
def doi_mat_khau(request):
    user = request.user
    bat_buoc = phai_doi_mat_khau(user)
    form = CustomPasswordChangeForm(user, request.POST or None)
    if request.method == 'POST':
        cu = request.POST.get('old_password', '')
        moi = request.POST.get('new_password1', '')
        if form.is_valid() and moi == cu:
            form.add_error('new_password1', 'Mật khẩu mới phải khác mật khẩu hiện tại.')
        if form.is_valid() and not form.errors:
            user = form.save()
            update_session_auth_hash(request, user)
            dat_co_doi_mat_khau(user, False)
            ghi_nhat_ky(request, 'change_password', chi_tiet='Đổi mật khẩu' + (' (bắt buộc)' if bat_buoc else ''))
            messages.success(request, 'Đổi mật khẩu thành công.')
            return redirect(_dich_den(request, user))
    return render(request, 'students/doi_mat_khau.html', {
        'form': form, 'bat_buoc': bat_buoc, 'next': request.GET.get('next') or request.POST.get('next') or '',
        'quy_tac': password_validators_help_texts(),
    })

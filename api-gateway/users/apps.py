from django.apps import AppConfig


class UsersConfig(AppConfig):
    name = 'users'

    def ready(self):
        from . import checks  # noqa: F401  (đăng ký kiểm tra khoá bí mật mặc định)
        from django.contrib.auth.models import User

        def ho_ten(user):
            """Tên kiểu Việt: Họ và đệm (last_name) + Tên (first_name), đúng như form Người dùng & vai trò.
            Mặc định của Django là first_name + last_name nên trước đây thanh menu hiện "Hà Nguyễn Thu"."""
            return f'{user.last_name} {user.first_name}'.strip()
        User.get_full_name = ho_ten

"""API cấp token (/api/token/) có kèm vai trò để các service phân quyền."""
from rest_framework_simplejwt.serializers import TokenObtainPairSerializer
from rest_framework_simplejwt.views import TokenObtainPairView


class HumgTokenSerializer(TokenObtainPairSerializer):
    @classmethod
    def get_token(cls, user):
        from .views import user_role
        token = super().get_token(user)
        token['role'] = user_role(user)
        token['username'] = user.username
        return token


class HumgTokenView(TokenObtainPairView):
    serializer_class = HumgTokenSerializer

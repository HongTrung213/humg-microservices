from django.contrib import admin
from django.urls import path, include

urlpatterns = [
    path('admin/', admin.site.urls),
    path('api/dangky/', include('dangky.urls')),
    path('api/', include('training.urls')),
]

from django.contrib import admin
from django.urls import path, include

urlpatterns = [
    path('admin/', admin.site.urls),   # Django's default admin panel
    path('', include('journal.urls')), # All our app routes (home, login, dashboards)
    
]

from django.conf import settings
from django.conf.urls.static import static
from django.contrib import admin
from django.urls import include, path
from django.views.generic import RedirectView

urlpatterns = [
    path("", RedirectView.as_view(pattern_name="projects:list"), name="home"),
    # в задании есть и /project/list/, и /projects/list/, основной второй
    path("project/list/", RedirectView.as_view(pattern_name="projects:list")),
    path("admin/", admin.site.urls),
    path("users/", include("users.urls")),
    path("projects/", include("projects.urls")),
]

if settings.DEBUG:
    # при разработке аватары из media отдаёт сам django
    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)

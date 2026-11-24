from django.contrib import admin

from .models import Project


@admin.register(Project)
class ProjectAdmin(admin.ModelAdmin):
    list_display = ("id", "name", "owner", "status", "created_at")
    list_display_links = ("id", "name")
    list_filter = ("status", "created_at")
    search_fields = ("name", "description", "owner__email")
    raw_id_fields = ("owner",)
    filter_horizontal = ("participants",)

from django.contrib import admin
from django.contrib.auth.admin import UserAdmin as BaseUserAdmin
from django.contrib.auth.forms import AdminUserCreationForm, UserChangeForm

from .models import Skill, User


class UserCreationAdminForm(AdminUserCreationForm):
    class Meta:
        model = User
        fields = ("email", "name", "surname")


class UserChangeAdminForm(UserChangeForm):
    class Meta:
        model = User
        fields = (
            "email", "password", "name", "surname", "avatar", "about", "phone",
            "github_url", "skills", "is_active", "is_staff", "is_superuser",
            "groups", "user_permissions", "last_login",
        )


@admin.register(User)
class UserAdmin(BaseUserAdmin):
    form = UserChangeAdminForm
    add_form = UserCreationAdminForm
    list_display = ("id", "email", "name", "surname", "phone", "is_active", "is_staff")
    list_display_links = ("id", "email")
    list_filter = ("is_active", "is_staff", "is_superuser")
    search_fields = ("email", "name", "surname", "phone")
    ordering = User._meta.ordering
    filter_horizontal = ("skills", "groups", "user_permissions")
    fieldsets = (
        (None, {"fields": ("email", "password")}),
        ("Профиль", {"fields": ("name", "surname", "avatar", "about", "phone",
                                "github_url", "skills")}),
        ("Права", {"fields": ("is_active", "is_staff", "is_superuser",
                              "groups", "user_permissions")}),
        ("Даты", {"fields": ("last_login",)}),
    )
    add_fieldsets = (
        (None, {
            "classes": ("wide",),
            "fields": ("email", "name", "surname", "usable_password",
                       "password1", "password2"),
        }),
    )


@admin.register(Skill)
class SkillAdmin(admin.ModelAdmin):
    list_display = ("id", "name")
    search_fields = ("name",)

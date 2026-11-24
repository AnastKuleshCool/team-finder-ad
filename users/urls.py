from django.urls import path

from . import views

app_name = "users"

urlpatterns = [
    path("register/", views.register, name="register"),
    path("login/", views.login_view, name="login"),
    path("logout/", views.logout_view, name="logout"),
    path("list/", views.user_list, name="list"),
    path("edit-profile/", views.edit_profile, name="edit_profile"),
    path("change-password/", views.change_password, name="change_password"),
    path("skills/", views.skill_autocomplete, name="skill_autocomplete"),
    path("<int:user_id>/", views.user_detail, name="detail"),
    path("<int:user_id>/skills/add/", views.add_skill, name="add_skill"),
    # в задании адрес без слеша, а skills.js шлёт со слешем.
    # APPEND_SLASH не перенаправляет POST, поэтому тут оба варианта
    path("<int:user_id>/skills/add", views.add_skill),
    path("<int:user_id>/skills/<int:skill_id>/remove/", views.remove_skill, name="remove_skill"),
]

import json
import re
from http import HTTPStatus
from urllib.parse import urlencode

from django.contrib.auth import login, logout, update_session_auth_hash
from django.contrib.auth.decorators import login_required
from django.contrib.auth.forms import PasswordChangeForm
from django.db import transaction
from django.http import JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.utils.http import url_has_allowed_host_and_scheme
from django.views.decorators.csrf import ensure_csrf_cookie
from django.views.decorators.http import require_GET, require_POST

from team_finder.decorators import anonymous_required, json_error, json_login_required
from team_finder.pagination import paginate

from .forms import LoginForm, ProfileForm, RegistrationForm, SkillNameForm
from .models import Skill, User

AUTOCOMPLETE_LIMIT = 10


@anonymous_required
def register(request):
    form = RegistrationForm(request.POST if request.method == "POST" else None)
    if not form.is_valid():
        return render(request, "users/register.html", {"form": form})

    form.save()
    return redirect("users:login")


@anonymous_required
def login_view(request):
    form = LoginForm(request, data=request.POST if request.method == "POST" else None)
    if not form.is_valid():
        return render(request, "users/login.html", {"form": form})

    login(request, form.user)
    next_url = request.GET.get("next", "")
    if url_has_allowed_host_and_scheme(next_url, allowed_hosts={request.get_host()},
                                       require_https=request.is_secure()):
        return redirect(next_url)
    return redirect("projects:list")


@login_required
def logout_view(request):
    logout(request)
    return redirect("projects:list")


@ensure_csrf_cookie
def user_detail(request, user_id):
    profile_user = get_object_or_404(
        User.objects.prefetch_related("skills", "owned_projects__participants"),
        pk=user_id,
    )
    return render(request, "users/user-details.html", {"user": profile_user})


@login_required
def edit_profile(request):
    profile_user = User.objects.get(pk=request.user.pk)
    form = ProfileForm(
        data=request.POST if request.method == "POST" else None,
        files=request.FILES or None,
        instance=profile_user,
    )
    if not form.is_valid():
        return render(request, "users/edit_profile.html", {"form": form})

    form.save()
    return redirect("users:detail", user_id=profile_user.pk)


@login_required
def change_password(request):
    form = PasswordChangeForm(request.user, request.POST if request.method == "POST" else None)
    if not form.is_valid():
        return render(request, "users/change_password.html", {"form": form})

    user = form.save()
    update_session_auth_hash(request, user)
    return redirect("users:detail", user_id=user.pk)


def user_list(request):
    participants = User.objects.all()
    active_skill = request.GET.get("skill", "").strip() or None
    if active_skill:
        participants = participants.filter(skills__name=active_skill)

    page_obj = paginate(participants, request.GET.get("page", 1))
    query_prefix = urlencode({"skill": active_skill}) + "&" if active_skill else ""
    context = {
        "participants": participants,
        "page_obj": page_obj,
        "all_skills": Skill.objects.values_list("name", flat=True),
        "active_skill": active_skill,
        "query_prefix": query_prefix,
    }
    return render(request, "users/participants.html", context)


@require_GET
def skill_autocomplete(request):
    query = request.GET.get("q", "").strip()
    if not query:
        return JsonResponse([], safe=False)
    skills = (
        Skill.objects.filter(name__istartswith=query)
        .values("id", "name")[:AUTOCOMPLETE_LIMIT]
    )
    return JsonResponse(list(skills), safe=False)


def _read_request_data(request):
    if request.content_type != "application/json":
        return request.POST
    try:
        data = json.loads(request.body or b"{}")
    except ValueError:
        return None
    return data if isinstance(data, dict) else None


@require_POST
@json_login_required
@transaction.atomic
def add_skill(request, user_id):
    if request.user.pk != user_id:
        return json_error("Можно изменять только свои навыки", status=HTTPStatus.FORBIDDEN)

    data = _read_request_data(request)
    if data is None:
        return json_error("Некорректный JSON")

    skill_id = data.get("skill_id")
    created = False
    if skill_id not in (None, ""):
        if not re.fullmatch(r"[0-9]+", str(skill_id)):
            return json_error("Некорректный skill_id")
        skill = Skill.objects.filter(pk=skill_id).first()
        if skill is None:
            return json_error("Навык не найден", status=HTTPStatus.NOT_FOUND)
    else:
        form = SkillNameForm(data)
        if not form.is_valid():
            return json_error(form.errors["name"][0])
        name = form.cleaned_data["name"]
        skill, created = Skill.objects.get_or_create(name__iexact=name, defaults={"name": name})

    _, added = User.skills.through.objects.get_or_create(user_id=user_id, skill=skill)
    return JsonResponse(
        {
            "skill_id": skill.pk,
            "id": skill.pk,
            "name": skill.name,
            "created": created,
            "added": added,
        },
        status=HTTPStatus.CREATED if created else HTTPStatus.OK,
    )


@require_POST
@json_login_required
def remove_skill(request, user_id, skill_id):
    if request.user.pk != user_id:
        return json_error("Можно изменять только свои навыки", status=HTTPStatus.FORBIDDEN)
    skill = Skill.objects.filter(pk=skill_id).first()
    if skill is None:
        return json_error("Навык не найден", status=HTTPStatus.NOT_FOUND)
    if not request.user.skills.filter(pk=skill.pk).exists():
        return json_error("У пользователя нет этого навыка", status=HTTPStatus.NOT_FOUND)
    request.user.skills.remove(skill)
    return JsonResponse({"status": "ok", "skill_id": skill.pk, "removed": True})

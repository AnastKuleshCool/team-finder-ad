import json
import re
from urllib.parse import urlencode

from django.conf import settings
from django.contrib.auth import login, logout, update_session_auth_hash
from django.contrib.auth.decorators import login_required
from django.contrib.auth.forms import PasswordChangeForm
from django.core.paginator import Paginator
from django.db import IntegrityError, transaction
from django.http import JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.utils.http import url_has_allowed_host_and_scheme
from django.views.decorators.csrf import ensure_csrf_cookie
from django.views.decorators.http import require_GET, require_POST

from team_finder.decorators import json_error, json_login_required

from .forms import LoginForm, ProfileForm, RegistrationForm
from .models import Skill, User

AUTOCOMPLETE_LIMIT = 10


def register(request):
    if request.user.is_authenticated:
        return redirect("projects:list")
    form = RegistrationForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        form.save()
        # в функциональном описании и чек-листе после регистрации идём на вход,
        # в рекомендациях было по-другому, выбор описан в README
        return redirect("users:login")
    return render(request, "users/register.html", {"form": form})


def login_view(request):
    if request.user.is_authenticated:
        return redirect("projects:list")
    form = LoginForm(request, data=request.POST or None)
    if request.method == "POST" and form.is_valid():
        login(request, form.user)
        # если на вход отправил login_required, возвращаю обратно по next,
        # но только на адреса нашего сайта, чтобы не было открытого редиректа
        next_url = request.GET.get("next", "")
        if url_has_allowed_host_and_scheme(next_url, allowed_hosts={request.get_host()},
                                           require_https=request.is_secure()):
            return redirect(next_url)
        return redirect("projects:list")
    return render(request, "users/login.html", {"form": form})


def logout_view(request):
    # в шапке выход сделан обычной ссылкой, поэтому тут GET, а не POST
    logout(request)
    return redirect("projects:list")


@ensure_csrf_cookie
def user_detail(request, user_id):
    # в контексте user это владелец страницы (так ждёт шаблон),
    # а того, кто смотрит, шаблон берёт из request.user
    profile_user = get_object_or_404(
        User.objects.prefetch_related("skills", "owned_projects__participants"),
        pk=user_id,
    )
    return render(request, "users/user-details.html", {"user": profile_user})


@login_required
def edit_profile(request):
    # беру отдельную копию пользователя: при ошибке в форме ModelForm всё равно
    # пишет новые значения в instance, и в шапке было бы несохранённое имя
    profile_user = User.objects.get(pk=request.user.pk)
    form = ProfileForm(request.POST or None, request.FILES or None, instance=profile_user)
    if request.method == "POST" and form.is_valid():
        form.save()
        return redirect("users:detail", user_id=profile_user.pk)
    return render(request, "users/edit_profile.html", {"form": form})


@login_required
def change_password(request):
    form = PasswordChangeForm(request.user, request.POST or None)
    if request.method == "POST" and form.is_valid():
        user = form.save()
        # без этого после смены пароля пользователя выкинет из аккаунта
        update_session_auth_hash(request, user)
        return redirect("users:detail", user_id=user.pk)
    return render(request, "users/change_password.html", {"form": form})


def user_list(request):
    participants = User.objects.order_by("-id")
    active_skill = request.GET.get("skill", "").strip() or None
    if active_skill:
        # точное совпадение по названию, как написано в описании фильтра
        participants = participants.filter(skills__name=active_skill)

    page_obj = Paginator(participants, settings.ITEMS_PER_PAGE).get_page(
        request.GET.get("page")
    )
    # добавляется к ссылкам пагинации, чтобы фильтр не терялся на других страницах
    query_prefix = urlencode({"skill": active_skill}) + "&" if active_skill else ""
    context = {
        "participants": participants,
        "page_obj": page_obj,
        "all_skills": Skill.objects.order_by("name").values_list("name", flat=True),
        "active_skill": active_skill,
        "query_prefix": query_prefix,
    }
    return render(request, "users/participants.html", context)


@require_GET
def skill_autocomplete(request):
    query = request.GET.get("q", "").strip()
    if not query:
        return JsonResponse([], safe=False)
    # фильтр, сортировка и limit делаются в sql, из базы приходит максимум 10 строк
    skills = (
        Skill.objects.filter(name__istartswith=query)
        .order_by("name")
        .values("id", "name")[:AUTOCOMPLETE_LIMIT]
    )
    return JsonResponse(list(skills), safe=False)


def _read_request_data(request):
    # skills.js шлёт json, но обычную форму тоже принимаю
    if request.content_type == "application/json":
        try:
            data = json.loads(request.body or b"{}")
        except (ValueError, UnicodeDecodeError):
            return None
        return data if isinstance(data, dict) else None
    return request.POST


def _get_or_create_skill(name):
    # ищу навык без учёта регистра, если нет, то создаю. возвращает (skill, created)
    skill = Skill.objects.filter(name__iexact=name).first()
    if skill:
        return skill, False
    try:
        with transaction.atomic():
            return Skill.objects.create(name=name), True
    except IntegrityError:
        # на случай, если такой же навык успел создать другой запрос
        return Skill.objects.get(name__iexact=name), False


@require_POST
@json_login_required
def add_skill(request, user_id):
    if request.user.pk != user_id:
        return json_error("Можно изменять только свои навыки", status=403)

    data = _read_request_data(request)
    if data is None:
        return json_error("Некорректный JSON")

    skill_id = data.get("skill_id")
    name = data.get("name")
    created = False
    if skill_id not in (None, ""):
        # только обычные цифры: isdigit() пропускает "²", и потом int() падает
        if isinstance(skill_id, bool) or not re.fullmatch(r"[0-9]+", str(skill_id)):
            return json_error("Некорректный skill_id")
        skill = Skill.objects.filter(pk=int(skill_id)).first()
        if skill is None:
            return json_error("Навык не найден", status=404)
    elif isinstance(name, str) and name.strip():
        name = " ".join(name.split())
        if not name.isprintable():
            # управляющие символы (например NUL) postgres не сохраняет, будет 500
            return json_error("Название навыка содержит недопустимые символы")
        max_length = Skill._meta.get_field("name").max_length
        if len(name) > max_length:
            return json_error(f"Название навыка длиннее {max_length} символов")
        skill, created = _get_or_create_skill(name)
    else:
        return json_error("Укажите skill_id или name")

    added = not request.user.skills.filter(pk=skill.pk).exists()
    if added:
        request.user.skills.add(skill)

    return JsonResponse(
        {
            "skill_id": skill.pk,
            "created": created,
            "added": added,
            # id и name нужны skills.js, чтобы нарисовать новый тег
            "id": skill.pk,
            "name": skill.name,
        },
        status=201 if created else 200,
    )


@require_POST
@json_login_required
def remove_skill(request, user_id, skill_id):
    if request.user.pk != user_id:
        return json_error("Можно изменять только свои навыки", status=403)
    skill = Skill.objects.filter(pk=skill_id).first()
    if skill is None:
        return json_error("Навык не найден", status=404)
    if not request.user.skills.filter(pk=skill.pk).exists():
        return json_error("У пользователя нет этого навыка", status=404)
    # удаляю только связь, сам навык остаётся в базе для других
    request.user.skills.remove(skill)
    return JsonResponse({"status": "ok", "skill_id": skill.pk, "removed": True})

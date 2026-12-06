from http import HTTPStatus

from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.db import transaction
from django.http import JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.csrf import ensure_csrf_cookie
from django.views.decorators.http import require_POST

from team_finder.decorators import json_error, json_login_required
from team_finder.pagination import paginate

from .forms import ProjectForm
from .models import Project


def project_list(request):
    projects = Project.objects.select_related("owner").prefetch_related("participants")
    page_obj = paginate(projects, request.GET.get("page", 1))
    context = {
        "projects": page_obj.object_list,
        "page_obj": page_obj,
        "query_prefix": "",
    }
    return render(request, "projects/project_list.html", context)


@ensure_csrf_cookie
def project_detail(request, project_id):
    project = get_object_or_404(
        Project.objects.select_related("owner").prefetch_related("participants"),
        pk=project_id,
    )
    return render(request, "projects/project-details.html", {"project": project})


@login_required
def create_project(request):
    form = ProjectForm(request.POST if request.method == "POST" else None)
    if not form.is_valid():
        return render(request, "projects/create-project.html", {"form": form, "is_edit": False})

    with transaction.atomic():
        project = form.save(commit=False)
        project.owner = request.user
        project.save()
        project.participants.add(request.user)
    return redirect(project)


@login_required
def edit_project(request, project_id):
    project = get_object_or_404(Project, pk=project_id)
    if project.owner_id != request.user.pk:
        raise PermissionDenied("Редактировать проект может только автор")
    form = ProjectForm(request.POST if request.method == "POST" else None, instance=project)
    if not form.is_valid():
        return render(request, "projects/create-project.html", {"form": form, "is_edit": True})

    form.save()
    return redirect(project)


def _get_project_or_none(project_id):
    return Project.objects.filter(pk=project_id).first()


@require_POST
@json_login_required
def complete_project(request, project_id):
    project = _get_project_or_none(project_id)
    if project is None:
        return json_error("Проект не найден", status=HTTPStatus.NOT_FOUND)
    if project.owner_id != request.user.pk:
        return json_error("Завершить проект может только автор", status=HTTPStatus.FORBIDDEN)
    if project.status != Project.Status.OPEN:
        return json_error("Проект уже завершён")
    project.status = Project.Status.CLOSED
    project.save(update_fields=["status"])
    return JsonResponse({"status": "ok", "project_status": project.status})


@require_POST
@json_login_required
def toggle_participate(request, project_id):
    project = _get_project_or_none(project_id)
    if project is None:
        return json_error("Проект не найден", status=HTTPStatus.NOT_FOUND)
    if project.owner_id == request.user.pk:
        return json_error("Автор не может отказаться от участия в своём проекте")

    if project.participants.filter(pk=request.user.pk).exists():
        project.participants.remove(request.user)
        is_participant = False
    else:
        if project.status != Project.Status.OPEN:
            return json_error("Проект закрыт, вступить в него нельзя")
        project.participants.add(request.user)
        is_participant = True
    return JsonResponse({"status": "ok", "participant": is_participant})

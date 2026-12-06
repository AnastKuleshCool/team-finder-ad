from http import HTTPStatus
from io import StringIO
from tempfile import TemporaryDirectory
from unittest import enterModuleContext

from django.core.management import call_command
from django.test import Client, TestCase, override_settings
from django.urls import reverse

from users.models import User

from .models import Project


def setUpModule():
    media_root = enterModuleContext(TemporaryDirectory())
    enterModuleContext(override_settings(MEDIA_ROOT=media_root))


def make_user(email, name="Иван"):
    return User.objects.create_user(email=email, name=name, surname="Тестов", password="pass12345")


class ProjectPagesTests(TestCase):
    def setUp(self):
        self.owner = make_user("owner@example.com", name="Автор")
        self.other = make_user("other@example.com", name="Другой")

    def test_root_redirects_to_list(self):
        self.assertRedirects(self.client.get("/"), reverse("projects:list"))
        self.assertRedirects(self.client.get("/project/list/"), reverse("projects:list"))

    def test_list_order_and_pagination(self):
        projects = [Project.objects.create(name=f"P{i}", owner=self.owner) for i in range(13)]
        response = self.client.get(reverse("projects:list"))
        page = response.context["page_obj"]
        self.assertEqual(len(page.object_list), 12)
        self.assertEqual(page.object_list[0], projects[-1])
        self.assertContains(response, f'href="/projects/{projects[-1].pk}"')
        self.assertContains(response, f'href="/users/{self.owner.pk}"')
        response = self.client.get(reverse("projects:list"), {"page": 2})
        self.assertEqual(list(response.context["page_obj"].object_list), [projects[0]])

    def test_detail_page(self):
        project = Project.objects.create(name="Детали", description="Описание",
                                         owner=self.owner)
        response = self.client.get(reverse("projects:detail", args=[project.pk]))
        self.assertContains(response, "Детали")
        self.assertContains(response, "Описание")
        self.assertNotContains(response, "complete-project-btn")
        self.assertNotContains(response, "participate-btn")
        self.assertEqual(self.client.get("/projects/999/").status_code, HTTPStatus.NOT_FOUND)

        self.client.force_login(self.owner)
        response = self.client.get(reverse("projects:detail", args=[project.pk]))
        self.assertContains(response, "complete-project-btn")


class ProjectFormTests(TestCase):
    def setUp(self):
        self.owner = make_user("owner@example.com")
        self.other = make_user("other@example.com")

    def test_guest_cannot_create(self):
        url = reverse("projects:create")
        response = self.client.post(url, {"name": "X", "status": "open"})
        self.assertRedirects(response, f"{reverse('users:login')}?next={url}")
        self.assertFalse(Project.objects.exists())

    def test_create_sets_owner_and_participant(self):
        self.client.force_login(self.owner)
        response = self.client.get(reverse("projects:create"))
        self.assertFalse(response.context["is_edit"])
        response = self.client.post(reverse("projects:create"), {
            "name": "Новый проект", "description": "", "github_url": "https://github.com/a/b",
            "status": "open",
            "owner": self.other.pk,
        })
        project = Project.objects.get()
        self.assertRedirects(response, reverse("projects:detail", args=[project.pk]))
        self.assertEqual(project.owner, self.owner)
        self.assertEqual(list(project.participants.all()), [self.owner])
        self.assertEqual(list(self.owner.owned_projects.all()), [project])
        self.assertEqual(list(self.owner.participated_projects.all()), [project])

    def test_create_validation_errors(self):
        self.client.force_login(self.owner)
        response = self.client.post(reverse("projects:create"), {
            "name": "", "github_url": "https://gitlab.com/a/b", "status": "maybe",
        })
        self.assertEqual(response.status_code, HTTPStatus.OK)
        form = response.context["form"]
        self.assertEqual(set(form.errors), {"name", "github_url", "status"})
        self.assertContains(response, "github.com")
        self.assertFalse(Project.objects.exists())

    def test_edit_by_owner(self):
        project = Project.objects.create(name="Старое", owner=self.owner)
        self.client.force_login(self.owner)
        url = reverse("projects:edit", args=[project.pk])
        response = self.client.get(url)
        self.assertTrue(response.context["is_edit"])
        self.assertEqual(response.context["form"].initial["name"], "Старое")
        response = self.client.post(url, {"name": "Новое", "status": "closed"})
        self.assertRedirects(response, reverse("projects:detail", args=[project.pk]))
        project.refresh_from_db()
        self.assertEqual((project.name, project.status), ("Новое", "closed"))

    def test_edit_by_other_is_forbidden(self):
        project = Project.objects.create(name="Чужое", owner=self.owner)
        self.client.force_login(self.other)
        url = reverse("projects:edit", args=[project.pk])
        self.assertEqual(self.client.get(url).status_code, HTTPStatus.FORBIDDEN)
        self.assertEqual(self.client.post(url, {"name": "Взлом", "status": "open"}).status_code,
                         HTTPStatus.FORBIDDEN)
        project.refresh_from_db()
        self.assertEqual(project.name, "Чужое")


class ProjectActionsTests(TestCase):
    def setUp(self):
        self.owner = make_user("owner@example.com")
        self.other = make_user("other@example.com")
        self.project = Project.objects.create(name="Проект", owner=self.owner)
        self.project.participants.add(self.owner)
        self.complete_url = reverse("projects:complete", args=[self.project.pk])
        self.toggle_url = reverse("projects:toggle_participate", args=[self.project.pk])

    def test_complete_by_owner(self):
        self.client.force_login(self.owner)
        response = self.client.post(self.complete_url)
        self.assertEqual(response.json(), {"status": "ok", "project_status": "closed"})
        self.project.refresh_from_db()
        self.assertEqual(self.project.status, Project.Status.CLOSED)
        self.assertEqual(self.client.post(self.complete_url).status_code, HTTPStatus.BAD_REQUEST)

    def test_complete_permissions(self):
        self.assertEqual(self.client.post(self.complete_url).status_code, HTTPStatus.UNAUTHORIZED)
        self.client.force_login(self.other)
        self.assertEqual(self.client.post(self.complete_url).status_code, HTTPStatus.FORBIDDEN)
        self.assertEqual(
            self.client.get(self.complete_url).status_code,
            HTTPStatus.METHOD_NOT_ALLOWED,
        )
        self.project.refresh_from_db()
        self.assertEqual(self.project.status, Project.Status.OPEN)

    def test_join_and_leave(self):
        self.client.force_login(self.other)
        response = self.client.post(self.toggle_url)
        self.assertEqual(response.json(), {"status": "ok", "participant": True})
        self.assertIn(self.other, self.project.participants.all())

        response = self.client.post(self.toggle_url)
        self.assertEqual(response.json(), {"status": "ok", "participant": False})
        self.assertNotIn(self.other, self.project.participants.all())

        response = self.client.post(f"/projects/{self.project.pk}/toggle-participate")
        self.assertEqual(response.json()["participant"], True)

    def test_guest_and_owner_cannot_toggle(self):
        self.assertEqual(self.client.post(self.toggle_url).status_code, HTTPStatus.UNAUTHORIZED)
        self.client.force_login(self.owner)
        self.assertEqual(self.client.post(self.toggle_url).status_code, HTTPStatus.BAD_REQUEST)
        self.assertIn(self.owner, self.project.participants.all())

    def test_cannot_join_closed_project_but_can_leave(self):
        self.project.participants.add(self.other)
        self.project.status = Project.Status.CLOSED
        self.project.save()
        newcomer = make_user("new@example.com")
        self.client.force_login(newcomer)
        self.assertEqual(self.client.post(self.toggle_url).status_code, HTTPStatus.BAD_REQUEST)
        self.client.force_login(self.other)
        self.assertEqual(self.client.post(self.toggle_url).json()["participant"], False)

    def test_missing_project_returns_json_404(self):
        self.client.force_login(self.other)
        for name in ("projects:complete", "projects:toggle_participate"):
            response = self.client.post(reverse(name, args=[999]))
            self.assertEqual(response.status_code, HTTPStatus.NOT_FOUND)
            self.assertEqual(response.json()["status"], "error")

    def test_participate_requires_csrf(self):
        client = Client(enforce_csrf_checks=True)
        client.force_login(self.other)
        self.assertEqual(client.post(self.toggle_url).status_code, HTTPStatus.FORBIDDEN)
        self.assertEqual(client.post(self.complete_url).status_code, HTTPStatus.FORBIDDEN)
        self.assertNotIn(self.other, self.project.participants.all())


class AdminTests(TestCase):
    def setUp(self):
        self.admin = User.objects.create_superuser(email="root@example.com", password="x",
                                                   name="Root", surname="Admin")
        self.client.force_login(self.admin)

    def test_admin_pages_open(self):
        user = make_user("someone@example.com")
        project = Project.objects.create(name="P", owner=user)
        for url in (
            "/admin/users/user/",
            "/admin/users/user/add/",
            f"/admin/users/user/{user.pk}/change/",
            f"/admin/users/user/{user.pk}/password/",
            "/admin/users/skill/",
            "/admin/projects/project/",
            f"/admin/projects/project/{project.pk}/change/",
        ):
            with self.subTest(url=url):
                self.assertEqual(self.client.get(url).status_code, HTTPStatus.OK)

    def test_admin_creates_user_and_changes_password(self):
        response = self.client.post("/admin/users/user/add/", {
            "email": "Created@Example.com", "name": "Новый", "surname": "Пользователь",
            "usable_password": "true", "password1": "Strong-pass-1", "password2": "Strong-pass-1",
        })
        self.assertEqual(response.status_code, HTTPStatus.FOUND)
        user = User.objects.get(email="created@example.com")
        self.assertTrue(user.avatar)

        response = self.client.post(f"/admin/users/user/{user.pk}/password/", {
            "password1": "Another-pass-2", "password2": "Another-pass-2",
        })
        self.assertEqual(response.status_code, HTTPStatus.FOUND)
        user.refresh_from_db()
        self.assertTrue(user.check_password("Another-pass-2"))


class DemoDataCommandTests(TestCase):
    def test_command_is_idempotent_and_keeps_user_data(self):
        own = make_user("real@example.com")
        call_command("load_demo_data", stdout=StringIO())
        counts = (User.objects.count(), Project.objects.count())
        call_command("load_demo_data", stdout=StringIO())
        self.assertEqual((User.objects.count(), Project.objects.count()), counts)
        self.assertTrue(User.objects.filter(pk=own.pk).exists())
        demo_users = User.objects.filter(email__endswith="@demo.teamfinder")
        self.assertGreaterEqual(demo_users.count(), 3)
        for user in demo_users:
            self.assertTrue(user.owned_projects.exists())

import shutil
import tempfile

from django.core.exceptions import ValidationError
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import Client, TestCase, override_settings
from django.urls import reverse
from PIL import Image

from projects.models import Project

from .forms import ProfileForm
from .models import Skill, User
from .validators import normalize_phone, validate_github_url, validate_phone

TEMP_MEDIA_ROOT = tempfile.mkdtemp()


def tearDownModule():
    shutil.rmtree(TEMP_MEDIA_ROOT, ignore_errors=True)


def make_user(email, name="Иван", password="pass12345", **extra):
    return User.objects.create_user(email=email, password=password, name=name,
                                    surname="Тестов", **extra)


@override_settings(MEDIA_ROOT=TEMP_MEDIA_ROOT)
class UserModelTests(TestCase):
    def test_create_user_hashes_password_and_lowercases_email(self):
        user = make_user("Ivan@Example.COM")
        self.assertEqual(user.email, "ivan@example.com")
        self.assertNotEqual(user.password, "pass12345")
        self.assertTrue(user.check_password("pass12345"))
        self.assertFalse(user.is_staff)

    def test_create_superuser(self):
        admin = User.objects.create_superuser(email="admin@example.com", password="x",
                                              name="Админ", surname="Главный")
        self.assertTrue(admin.is_staff)
        self.assertTrue(admin.is_superuser)

    def test_avatar_generated_with_cyrillic_letter(self):
        user = make_user("ava@example.com", name="Жанна")
        self.assertTrue(user.avatar.name.startswith("avatars/avatar_"))
        with Image.open(user.avatar.path) as image:
            self.assertEqual(image.size, (256, 256))
            # фон однотонный, значит если цветов больше одного, то буква нарисовалась
            corner = image.getpixel((2, 2))
            colors = {color for _, color in image.getcolors(maxcolors=256 * 256)}
            self.assertGreater(len(colors), 1)
            self.assertIn(corner, colors)

    def test_avatar_not_regenerated_on_save(self):
        user = make_user("keep@example.com")
        name = user.avatar.name
        user.about = "Обновил описание"
        user.save()
        self.assertEqual(user.avatar.name, name)

    def test_skills_relation_is_many_to_many(self):
        user = make_user("skills@example.com")
        python, django = Skill.objects.create(name="Python"), Skill.objects.create(name="Django")
        user.skills.add(python, django)
        self.assertEqual(list(user.skills.all()), [django, python])
        self.assertEqual(list(python.users.all()), [user])


class ValidatorTests(TestCase):
    def test_normalize_phone(self):
        self.assertEqual(normalize_phone("89991234567"), "+79991234567")
        self.assertEqual(normalize_phone("+79991234567"), "+79991234567")
        self.assertIsNone(normalize_phone(""))
        self.assertIsNone(normalize_phone(None))

    def test_phone_only_ascii_digits(self):
        validate_phone("+71234567890")
        with self.assertRaises(ValidationError):
            validate_phone("+7١٢٣٤٥٦٧٨٩٠")

    def test_github_url_accepts_github(self):
        for url in ("https://github.com/user", "http://www.github.com/user/repo"):
            validate_github_url(url)

    def test_github_url_rejects_lookalikes(self):
        for url in (
            "https://github.com.example.org/user",
            "https://example.org/github.com",
            "https://notgithub.com/user",
            "ftp://github.com/user",
            "https://gist.github.com.evil.io/",
        ):
            with self.subTest(url=url), self.assertRaises(ValidationError):
                validate_github_url(url)


@override_settings(MEDIA_ROOT=TEMP_MEDIA_ROOT)
class AuthViewsTests(TestCase):
    def test_register_creates_user_and_redirects_to_login(self):
        response = self.client.post(reverse("users:register"), {
            "name": "Анна", "surname": "Смирнова",
            "email": "Anna@Example.com", "password": "secret-pass-123",
        })
        self.assertRedirects(response, reverse("users:login"))
        user = User.objects.get(email="anna@example.com")
        self.assertTrue(user.check_password("secret-pass-123"))
        self.assertIsNone(user.phone)

    def test_register_duplicate_email_shows_error(self):
        make_user("dup@example.com")
        response = self.client.post(reverse("users:register"), {
            "name": "А", "surname": "Б", "email": "DUP@example.com", "password": "x12345678",
        })
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "уже зарегистрирован")
        self.assertEqual(User.objects.count(), 1)

    def test_login_after_changing_password_to_one_with_spaces(self):
        user = make_user("spaces@example.com", password="Old-pass-123")
        self.client.force_login(user)
        new_password = "  New-pass-456  "

        response = self.client.post(reverse("users:change_password"), {
            "old_password": "Old-pass-123",
            "new_password1": new_password,
            "new_password2": new_password,
        })
        self.assertRedirects(response, reverse("users:detail", args=[user.pk]))

        self.client.logout()
        response = self.client.post(reverse("users:login"), {
            "email": user.email,
            "password": new_password,
        })
        self.assertRedirects(response, reverse("projects:list"))
        self.assertEqual(self.client.session["_auth_user_id"], str(user.pk))

    def test_register_missing_fields(self):
        response = self.client.post(reverse("users:register"), {"email": "a@b.ru"})
        self.assertEqual(response.status_code, 200)
        self.assertFalse(User.objects.exists())

    def test_login_and_logout(self):
        make_user("login@example.com")
        response = self.client.post(reverse("users:login"), {
            "email": "LOGIN@example.com", "password": "pass12345",
        })
        self.assertRedirects(response, reverse("projects:list"))
        self.assertIn("_auth_user_id", self.client.session)

        response = self.client.get(reverse("users:logout"))
        self.assertRedirects(response, reverse("projects:list"))
        self.assertNotIn("_auth_user_id", self.client.session)

    def test_login_redirects_to_safe_next(self):
        make_user("next@example.com")
        data = {"email": "next@example.com", "password": "pass12345"}
        url = reverse("users:login")
        response = self.client.post(f"{url}?next=/projects/create-project/", data)
        self.assertRedirects(response, reverse("projects:create"))
        self.client.logout()
        response = self.client.post(f"{url}?next=https://evil.example.com/", data)
        self.assertRedirects(response, reverse("projects:list"))

    def test_login_wrong_password(self):
        make_user("wrong@example.com")
        response = self.client.post(reverse("users:login"), {
            "email": "wrong@example.com", "password": "nope",
        })
        self.assertContains(response, "Неверный email или пароль")

    def test_blocked_user_cannot_login(self):
        make_user("blocked@example.com", is_active=False)
        response = self.client.post(reverse("users:login"), {
            "email": "blocked@example.com", "password": "pass12345",
        })
        self.assertContains(response, "Неверный email или пароль")

    def test_change_password(self):
        user = make_user("pwd@example.com")
        self.client.force_login(user)
        url = reverse("users:change_password")
        response = self.client.post(url, {
            "old_password": "wrong", "new_password1": "NewPass-987", "new_password2": "NewPass-987",
        })
        self.assertEqual(response.status_code, 200)
        user.refresh_from_db()
        self.assertTrue(user.check_password("pass12345"))

        response = self.client.post(url, {
            "old_password": "pass12345",
            "new_password1": "NewPass-987", "new_password2": "NewPass-987",
        })
        self.assertRedirects(response, reverse("users:detail", args=[user.pk]))
        user.refresh_from_db()
        self.assertTrue(user.check_password("NewPass-987"))
        # после смены пароля не должно разлогинить
        self.assertEqual(self.client.get(url).status_code, 200)

    def test_pages_for_authenticated_only(self):
        for name in ("users:edit_profile", "users:change_password"):
            response = self.client.get(reverse(name))
            self.assertRedirects(response, f"{reverse('users:login')}?next={reverse(name)}")


@override_settings(MEDIA_ROOT=TEMP_MEDIA_ROOT)
class ProfileTests(TestCase):
    def setUp(self):
        self.user = make_user("owner@example.com")
        self.client.force_login(self.user)
        self.url = reverse("users:edit_profile")

    def profile_data(self, **overrides):
        data = {"name": "Иван", "surname": "Тестов", "about": "", "phone": "",
                "github_url": ""}
        data.update(overrides)
        return data

    def test_edit_profile_normalizes_phone(self):
        response = self.client.post(self.url, self.profile_data(phone="89991112233"))
        self.assertRedirects(response, reverse("users:detail", args=[self.user.pk]))
        self.user.refresh_from_db()
        self.assertEqual(self.user.phone, "+79991112233")

    def test_phone_unique_across_formats(self):
        make_user("other@example.com", phone="+79991112233")
        response = self.client.post(self.url, self.profile_data(phone="89991112233"))
        self.assertContains(response, "уже указан у другого пользователя")
        self.user.refresh_from_db()
        self.assertIsNone(self.user.phone)

    def test_saving_own_unchanged_phone(self):
        self.user.phone = "+79991112233"
        self.user.save()
        response = self.client.post(self.url, self.profile_data(phone="89991112233"))
        self.assertEqual(response.status_code, 302)

    def test_several_users_without_phone(self):
        make_user("nophone@example.com")
        response = self.client.post(self.url, self.profile_data(about="Без телефона"))
        self.assertEqual(response.status_code, 302)

    def test_invalid_phone_and_github(self):
        response = self.client.post(self.url, self.profile_data(
            phone="12345", github_url="https://github.com.example.org/me"))
        self.assertContains(response, "8XXXXXXXXXX")
        self.assertContains(response, "github.com")

    def test_about_max_length(self):
        form = ProfileForm(self.profile_data(about="x" * 257), instance=self.user)
        self.assertFalse(form.is_valid())
        self.assertIn("about", form.errors)

    def test_failed_edit_does_not_change_header(self):
        response = self.client.post(self.url, self.profile_data(name="Новое", phone="bad"))
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.wsgi_request.user.name, "Иван")

    def test_upload_own_avatar(self):
        image = Image.new("RGB", (40, 40), "red")
        upload = tempfile.SpooledTemporaryFile()
        image.save(upload, format="PNG")
        upload.seek(0)
        avatar = SimpleUploadedFile("me.png", upload.read(), content_type="image/png")
        response = self.client.post(self.url, self.profile_data(avatar=avatar))
        self.assertEqual(response.status_code, 302)
        self.user.refresh_from_db()
        self.assertIn("me", self.user.avatar.name)

    def test_upload_not_an_image(self):
        bad = SimpleUploadedFile("bad.png", b"not an image", content_type="image/png")
        response = self.client.post(self.url, self.profile_data(avatar=bad))
        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.context["form"].errors.get("avatar"))


@override_settings(MEDIA_ROOT=TEMP_MEDIA_ROOT)
class UserPagesTests(TestCase):
    def test_profile_context_keeps_request_user(self):
        owner = make_user("page@example.com", name="Олег")
        visitor = make_user("visitor@example.com", name="Гость")
        Project.objects.create(name="Проект Олега", owner=owner)
        skill = Skill.objects.create(name="Go")
        owner.skills.add(skill)

        self.client.force_login(visitor)
        response = self.client.get(reverse("users:detail", args=[owner.pk]))
        self.assertEqual(response.context["user"], owner)
        self.assertEqual(response.wsgi_request.user, visitor)
        self.assertContains(response, "Проект Олега")
        self.assertContains(response, "Go")
        self.assertNotContains(response, "add-skill-btn")
        self.assertNotContains(response, "remove-skill-btn")

        self.client.force_login(owner)
        response = self.client.get(reverse("users:detail", args=[owner.pk]))
        self.assertContains(response, "add-skill-btn")
        self.assertContains(response, "remove-skill-btn")

    def test_unknown_profile_404(self):
        self.assertEqual(self.client.get(reverse("users:detail", args=[999])).status_code, 404)

    def test_user_list_order_and_pagination(self):
        users = [make_user(f"u{i}@example.com", name=f"U{i}") for i in range(13)]
        response = self.client.get(reverse("users:list"))
        page = response.context["page_obj"]
        self.assertEqual(len(page.object_list), 12)
        self.assertEqual(page.object_list[0], users[-1])
        response = self.client.get(reverse("users:list"), {"page": 2})
        self.assertEqual(list(response.context["page_obj"].object_list), [users[0]])


@override_settings(MEDIA_ROOT=TEMP_MEDIA_ROOT)
class SkillFilterTests(TestCase):
    def setUp(self):
        self.cpp = Skill.objects.create(name="C++")
        self.python = Skill.objects.create(name="Python")
        Skill.objects.create(name="Assembler")
        self.alice = make_user("alice@example.com", name="Алиса")
        self.bob = make_user("bob@example.com", name="Боб")
        self.alice.skills.add(self.cpp, self.python)
        self.bob.skills.add(self.python)

    def test_context_and_exact_filter(self):
        response = self.client.get(reverse("users:list"), {"skill": "C++"})
        self.assertEqual(list(response.context["participants"]), [self.alice])
        self.assertEqual(response.context["active_skill"], "C++")
        self.assertEqual(list(response.context["all_skills"]), ["Assembler", "C++", "Python"])
        self.assertContains(response, 'href="?skill=C%2B%2B"')
        self.assertContains(response, "filter-chip active")
        self.assertContains(response, "Сбросить")

        response = self.client.get(reverse("users:list"), {"skill": "Pyth"})
        self.assertEqual(list(response.context["participants"]), [])

    def test_no_filter_shows_all(self):
        response = self.client.get(reverse("users:list"))
        self.assertIsNone(response.context["active_skill"])
        self.assertEqual(set(response.context["participants"]), {self.alice, self.bob})
        self.assertNotContains(response, "filter-chip active")

    def test_pagination_keeps_filter(self):
        for i in range(13):
            make_user(f"cpp{i}@example.com").skills.add(self.cpp)
        response = self.client.get(reverse("users:list"), {"skill": "C++"})
        self.assertEqual(response.context["query_prefix"], "skill=C%2B%2B&")
        self.assertContains(response, 'href="?skill=C%2B%2B&amp;page=2"')
        response = self.client.get(reverse("users:list"), {"skill": "C++", "page": 2})
        self.assertEqual(len(response.context["page_obj"].object_list), 2)


@override_settings(MEDIA_ROOT=TEMP_MEDIA_ROOT)
class SkillApiTests(TestCase):
    def setUp(self):
        self.user = make_user("skill-owner@example.com")
        self.other = make_user("skill-other@example.com")
        self.add_url = reverse("users:add_skill", args=[self.user.pk])

    def post_json(self, url, data):
        return self.client.post(url, data, content_type="application/json")

    def test_autocomplete_order_limit_and_prefix(self):
        for i in range(12):
            Skill.objects.create(name=f"Py{chr(ord('z') - i)}")
        Skill.objects.create(name="Java")
        response = self.client.get(reverse("users:skill_autocomplete"), {"q": "py"})
        data = response.json()
        self.assertEqual(len(data), 10)
        names = [item["name"] for item in data]
        self.assertEqual(names, sorted(names))
        self.assertEqual(set(data[0]), {"id", "name"})
        self.assertEqual(self.client.get(reverse("users:skill_autocomplete")).json(), [])

    def test_guest_cannot_add(self):
        response = self.post_json(self.add_url, {"name": "Go"})
        self.assertEqual(response.status_code, 401)
        self.assertFalse(Skill.objects.exists())

    def test_cannot_change_other_users_skills(self):
        self.client.force_login(self.other)
        response = self.post_json(self.add_url, {"name": "Go"})
        self.assertEqual(response.status_code, 403)
        skill = Skill.objects.create(name="Rust")
        self.user.skills.add(skill)
        url = reverse("users:remove_skill", args=[self.user.pk, skill.pk])
        self.assertEqual(self.client.post(url).status_code, 403)
        self.assertTrue(self.user.skills.filter(pk=skill.pk).exists())

    def test_create_new_skill_then_repeat(self):
        self.client.force_login(self.user)
        response = self.post_json(self.add_url, {"name": "  Kotlin  "})
        self.assertEqual(response.status_code, 201)
        data = response.json()
        skill = Skill.objects.get(name="Kotlin")
        self.assertEqual(data, {"skill_id": skill.pk, "created": True, "added": True,
                                "id": skill.pk, "name": "Kotlin"})

        response = self.post_json(self.add_url, {"name": "kotlin"})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["created"], False)
        self.assertEqual(response.json()["added"], False)
        self.assertEqual(Skill.objects.count(), 1)

    def test_add_existing_by_id(self):
        skill = Skill.objects.create(name="SQL")
        self.client.force_login(self.user)
        response = self.post_json(self.add_url, {"skill_id": skill.pk})
        self.assertEqual(response.json(), {"skill_id": skill.pk, "created": False,
                                           "added": True, "id": skill.pk, "name": "SQL"})
        self.assertTrue(self.user.skills.filter(pk=skill.pk).exists())

    def test_url_without_trailing_slash_and_form_data(self):
        self.client.force_login(self.user)
        response = self.client.post(f"/users/{self.user.pk}/skills/add", {"name": "Docker"})
        self.assertEqual(response.status_code, 201)

    def test_bad_input(self):
        self.client.force_login(self.user)
        cases = [
            {"name": "   "},
            {"name": "x" * 125},
            {"skill_id": "abc"},
            {"skill_id": True},
            {"skill_id": -1},
            {"name": "Py\u0000thon"},
            {},
        ]
        for payload in cases:
            with self.subTest(payload=payload):
                self.assertEqual(self.post_json(self.add_url, payload).status_code, 400)
        self.assertEqual(self.post_json(self.add_url, {"skill_id": 9999}).status_code, 404)
        response = self.client.post(self.add_url, "{bad json", content_type="application/json")
        self.assertEqual(response.status_code, 400)
        self.assertFalse(Skill.objects.exists())

    def test_get_not_allowed(self):
        self.client.force_login(self.user)
        self.assertEqual(self.client.get(self.add_url).status_code, 405)

    def test_remove_keeps_skill_in_db(self):
        skill = Skill.objects.create(name="Vue")
        self.user.skills.add(skill)
        self.other.skills.add(skill)
        self.client.force_login(self.user)
        url = reverse("users:remove_skill", args=[self.user.pk, skill.pk])
        response = self.client.post(url)
        self.assertEqual(response.status_code, 200)
        self.assertFalse(self.user.skills.filter(pk=skill.pk).exists())
        self.assertTrue(Skill.objects.filter(pk=skill.pk).exists())
        self.assertTrue(self.other.skills.filter(pk=skill.pk).exists())
        # удаляем второй раз и пробуем несуществующий навык
        self.assertEqual(self.client.post(url).status_code, 404)
        missing = reverse("users:remove_skill", args=[self.user.pk, 9999])
        self.assertEqual(self.client.post(missing).status_code, 404)


@override_settings(MEDIA_ROOT=TEMP_MEDIA_ROOT)
class CsrfTests(TestCase):
    # обычный тестовый клиент CSRF не проверяет, поэтому тут включаю проверку руками

    def setUp(self):
        self.client = Client(enforce_csrf_checks=True)
        self.user = make_user("csrf@example.com")
        self.client.force_login(self.user)

    def test_skill_add_requires_csrf_token(self):
        url = reverse("users:add_skill", args=[self.user.pk])
        response = self.client.post(url, {"name": "Go"}, content_type="application/json")
        self.assertEqual(response.status_code, 403)

        # а с токеном из куки запрос проходит
        self.client.get(reverse("users:detail", args=[self.user.pk]))
        token = self.client.cookies["csrftoken"].value
        response = self.client.post(url, {"name": "Go"}, content_type="application/json",
                                    headers={"X-CSRFToken": token})
        self.assertEqual(response.status_code, 201)

    def test_profile_form_requires_csrf_token(self):
        response = self.client.post(reverse("users:edit_profile"),
                                    {"name": "Хакер", "surname": "X"})
        self.assertEqual(response.status_code, 403)
        self.user.refresh_from_db()
        self.assertEqual(self.user.name, "Иван")

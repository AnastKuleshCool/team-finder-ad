from django.contrib.auth.models import AbstractBaseUser, BaseUserManager, PermissionsMixin
from django.db import models
from django.db.models.functions import Lower
from django.urls import reverse

from .avatars import generate_avatar
from .validators import normalize_phone, validate_github_url, validate_phone

SKILL_NAME_MAX_LENGTH = 124
USER_NAME_MAX_LENGTH = 124
PHONE_MAX_LENGTH = 12
ABOUT_MAX_LENGTH = 256


class Skill(models.Model):
    name = models.CharField("название", max_length=SKILL_NAME_MAX_LENGTH)

    class Meta:
        verbose_name = "навык"
        verbose_name_plural = "навыки"
        ordering = ("name",)
        constraints = [
            models.UniqueConstraint(Lower("name"), name="unique_skill_name_ci"),
        ]

    def __str__(self):
        return self.name


class UserManager(BaseUserManager):
    use_in_migrations = True

    def _create_user(self, email, password, **extra_fields):
        if not email:
            raise ValueError("Email обязателен")
        user = self.model(email=self.normalize_email(email).lower(), **extra_fields)
        user.set_password(password)
        user.save(using=self._db)
        return user

    def create_user(self, email, password=None, **extra_fields):
        extra_fields.setdefault("is_staff", False)
        extra_fields.setdefault("is_superuser", False)
        return self._create_user(email, password, **extra_fields)

    def create_superuser(self, email, password=None, **extra_fields):
        extra_fields.setdefault("is_staff", True)
        extra_fields.setdefault("is_superuser", True)
        if not extra_fields["is_staff"] or not extra_fields["is_superuser"]:
            raise ValueError("У суперпользователя is_staff и is_superuser должны быть True")
        return self._create_user(email, password, **extra_fields)


class User(AbstractBaseUser, PermissionsMixin):
    email = models.EmailField(
        "email", unique=True,
        error_messages={"unique": "Пользователь с таким email уже зарегистрирован."},
    )
    name = models.CharField("имя", max_length=USER_NAME_MAX_LENGTH)
    surname = models.CharField("фамилия", max_length=USER_NAME_MAX_LENGTH)
    avatar = models.ImageField("аватар", upload_to="avatars/")
    phone = models.CharField(
        "телефон", max_length=PHONE_MAX_LENGTH, blank=True, default="",
        validators=[validate_phone],
    )
    github_url = models.URLField("GitHub", blank=True, validators=[validate_github_url])
    about = models.TextField("о себе", max_length=ABOUT_MAX_LENGTH, blank=True)
    skills = models.ManyToManyField(Skill, related_name="users", blank=True,
                                    verbose_name="навыки")
    is_active = models.BooleanField("активен", default=True)
    is_staff = models.BooleanField("администратор", default=False)

    objects = UserManager()

    USERNAME_FIELD = "email"
    EMAIL_FIELD = "email"
    REQUIRED_FIELDS = ["name", "surname"]

    class Meta:
        verbose_name = "пользователь"
        verbose_name_plural = "пользователи"
        ordering = ("-id",)
        constraints = [
            models.UniqueConstraint(
                fields=("phone",),
                condition=~models.Q(phone=""),
                name="unique_nonempty_user_phone",
                violation_error_message="Этот номер телефона уже указан у другого пользователя.",
            ),
        ]

    def __str__(self):
        return f"{self.name} {self.surname} <{self.email}>"

    def save(self, *args, **kwargs):
        if not self.avatar:
            avatar_file = generate_avatar(self.name)
            self.avatar.save(avatar_file.name, avatar_file, save=False)
        self.phone = normalize_phone(self.phone)
        super().save(*args, **kwargs)

    def get_absolute_url(self):
        return reverse("users:detail", args=[self.pk])

    def clean(self):
        super().clean()
        if self.email:
            self.email = self.email.lower()
        self.phone = normalize_phone(self.phone)

from django.conf import settings
from django.db import models
from django.urls import reverse

from users.validators import validate_github_url


class Project(models.Model):
    STATUS_OPEN = "open"
    STATUS_CLOSED = "closed"
    # значения как в задании, а подписи на русском,
    # потому что в форме в списке должно быть "Открыт"/"Закрыт"
    STATUS_CHOICES = [
        (STATUS_OPEN, "Открыт"),
        (STATUS_CLOSED, "Закрыт"),
    ]

    name = models.CharField("название", max_length=200)
    description = models.TextField("описание", blank=True)
    owner = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="owned_projects",
        verbose_name="автор",
    )
    created_at = models.DateTimeField("дата создания", auto_now_add=True, db_index=True)
    github_url = models.URLField("GitHub", blank=True, validators=[validate_github_url])
    status = models.CharField("статус", max_length=6, choices=STATUS_CHOICES,
                              default=STATUS_OPEN)
    participants = models.ManyToManyField(
        settings.AUTH_USER_MODEL,
        related_name="participated_projects",
        blank=True,
        verbose_name="участники",
    )

    class Meta:
        verbose_name = "проект"
        verbose_name_plural = "проекты"
        ordering = ("-created_at", "-id")

    def __str__(self):
        return self.name

    def get_absolute_url(self):
        return reverse("projects:detail", args=[self.pk])

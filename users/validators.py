import re
from urllib.parse import urlsplit

from django.core.exceptions import ValidationError

PHONE_RE = re.compile(r"^(?:8|\+7)[0-9]{10}$")
GITHUB_HOSTS = {"github.com", "www.github.com"}


def normalize_phone(value):
    value = (value or "").strip()
    if value.startswith("8"):
        return "+7" + value[1:]
    return value


def validate_phone(value):
    if value and not PHONE_RE.match(value.strip()):
        raise ValidationError(
            "Телефон должен быть в формате 8XXXXXXXXXX или +7XXXXXXXXXX.",
            code="invalid_phone",
        )


def validate_github_url(value):
    if not value:
        return
    parts = urlsplit(value)
    if parts.scheme not in ("http", "https") or parts.hostname not in GITHUB_HOSTS:
        raise ValidationError(
            "Ссылка должна вести на github.com.",
            code="invalid_github_url",
        )

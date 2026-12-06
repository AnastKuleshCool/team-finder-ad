import re
from urllib.parse import urlsplit

from django.core.exceptions import ValidationError

# по заданию можно только 8XXXXXXXXXX или +7XXXXXXXXXX
# пишу [0-9], а не \d, потому что \d в питоне пропускает и арабские цифры (١٢٣),
# и один и тот же номер можно было бы сохранить два раза
PHONE_RE = re.compile(r"^(?:8|\+7)[0-9]{10}$")
GITHUB_HOSTS = {"github.com", "www.github.com"}


def normalize_phone(value):
    # храню всё в виде +7..., чтобы 8... и +7... считались одним номером.
    # пустой телефон делаю None, потому что NULL в базе не равен другому NULL,
    # поэтому unique не ругается на пользователей без телефона
    if value is None:
        return None
    value = value.strip()
    if not value:
        return None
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
    # сравниваю hostname целиком, а не ищу подстроку "github.com",
    # иначе пройдут ссылки типа github.com.example.org или evil.com/github.com
    if not value:
        return
    parts = urlsplit(value)
    if parts.scheme not in ("http", "https") or parts.hostname not in GITHUB_HOSTS:
        raise ValidationError(
            "Ссылка должна вести на github.com.",
            code="invalid_github_url",
        )

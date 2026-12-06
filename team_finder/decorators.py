from functools import wraps
from http import HTTPStatus

from django.contrib.auth.decorators import user_passes_test
from django.http import JsonResponse

anonymous_required = user_passes_test(
    lambda user: user.is_anonymous, login_url="projects:list", redirect_field_name=None,
)


def json_login_required(view):
    @wraps(view)
    def wrapper(request, *args, **kwargs):
        if not request.user.is_authenticated:
            return json_error("Требуется авторизация", status=HTTPStatus.UNAUTHORIZED)
        return view(request, *args, **kwargs)

    return wrapper


def json_error(message, status=HTTPStatus.BAD_REQUEST):
    return JsonResponse({"status": "error", "message": message}, status=status)

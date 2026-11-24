from functools import wraps

from django.http import JsonResponse


def json_login_required(view):
    # как login_required, только для fetch-запросов: обычный делает редирект
    # на html-страницу входа, а js ждёт json, поэтому гостю отдаю 401
    @wraps(view)
    def wrapper(request, *args, **kwargs):
        if not request.user.is_authenticated:
            return JsonResponse(
                {"status": "error", "message": "Требуется авторизация"}, status=401
            )
        return view(request, *args, **kwargs)

    return wrapper


def json_error(message, status=400):
    return JsonResponse({"status": "error", "message": message}, status=status)

from django.conf import settings
from django.core.paginator import Paginator


def paginate(queryset, page_number):
    return Paginator(queryset, settings.ITEMS_PER_PAGE).get_page(page_number)

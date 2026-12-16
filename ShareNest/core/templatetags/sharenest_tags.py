from django import template
from django.conf import settings

register = template.Library()

STATUS_COLORS = {
    # borrow requests
    "pending": "warning",
    "approved": "info",
    "rejected": "danger",
    "cancelled": "secondary",
    "paid": "primary",
    "borrowed": "success",
    "return_pending": "warning",
    "completed": "success",
    # memberships
    "removed": "secondary",
    # complaints
    "open": "danger",
    "in_review": "warning",
    "resolved": "success",
    "closed": "secondary",
}


@register.filter
def status_color(value):
    return STATUS_COLORS.get(str(value), "secondary")


@register.filter
def money(value):
    try:
        return f"{settings.CURRENCY_SYMBOL}{float(value):,.2f}"
    except (TypeError, ValueError):
        return f"{settings.CURRENCY_SYMBOL}0.00"


@register.filter
def stars(value):
    """Render a numeric rating as star icons."""
    try:
        value = float(value)
    except (TypeError, ValueError):
        return ""
    html = ""
    for i in range(1, 6):
        if value >= i - 0.25:
            html += '<i class="bi bi-star-fill text-warning"></i>'
        elif value >= i - 0.75:
            html += '<i class="bi bi-star-half text-warning"></i>'
        else:
            html += '<i class="bi bi-star text-warning"></i>'
    from django.utils.safestring import mark_safe

    return mark_safe(html)


@register.simple_tag(takes_context=True)
def qs_without(context, *keys):
    """Current query string minus some keys (used by pagination/filters)."""
    request = context["request"]
    params = request.GET.copy()
    for key in keys:
        params.pop(key, None)
    return params.urlencode()

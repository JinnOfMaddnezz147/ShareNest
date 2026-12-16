from django.conf import settings


def nav_counts(request):
    """Numbers shown as badges in the navigation bar."""
    ctx = {"CURRENCY": settings.CURRENCY_SYMBOL, "COMMISSION_PERCENT": int(settings.COMMISSION_RATE * 100)}
    user = getattr(request, "user", None)
    if not user or not user.is_authenticated:
        return ctx

    from bookings.models import BorrowRequest
    from communities.models import Membership
    from feedback.models import Complaint

    ctx["nav_incoming"] = BorrowRequest.objects.filter(item__owner=user, status="pending").count()
    ctx["nav_to_pay"] = BorrowRequest.objects.filter(borrower=user, status="approved").exclude(
        fee_total=0, deposit_amount=0
    ).count()
    managed = user.managed_communities.filter(is_active=True)
    ctx["is_manager"] = managed.exists()
    if ctx["is_manager"]:
        ctx["nav_pending_members"] = Membership.objects.filter(
            community__in=managed, status="pending"
        ).count()
    if user.is_staff:
        ctx["nav_open_complaints"] = Complaint.objects.filter(status__in=["open", "in_review"]).count()
    return ctx

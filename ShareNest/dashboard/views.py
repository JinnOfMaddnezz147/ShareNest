from functools import wraps

from django.contrib import messages
from django.contrib.auth import get_user_model
from django.contrib.auth.decorators import login_required
from django.db.models import Count, Exists, OuterRef, Q, Sum
from django.http import Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST

from bookings.models import BorrowRequest, Transaction
from communities.models import Community, Membership
from feedback.forms import ComplaintResponseForm
from feedback.models import Complaint
from items.models import Category, Item

from .forms import CategoryForm, CommunityAdminForm

User = get_user_model()


def staff_required(view):
    """Only the platform Administrator (is_staff) may open the page."""

    @wraps(view)
    @login_required
    def wrapper(request, *args, **kwargs):
        if not request.user.is_staff:
            raise Http404()
        return view(request, *args, **kwargs)

    return wrapper


def manager_required(view):
    """Only a Community Manager (manager of >= 1 active community) may open the page."""

    @wraps(view)
    @login_required
    def wrapper(request, *args, **kwargs):
        if not request.user.managed_communities.filter(is_active=True).exists():
            raise Http404()
        return view(request, *args, **kwargs)

    return wrapper


def _managed_community(request, pk):
    return get_object_or_404(Community, pk=pk, manager=request.user, is_active=True)


# ==========================================================================
# Community Manager
# ==========================================================================
@manager_required
def manager_home(request):
    communities = request.user.managed_communities.filter(is_active=True).annotate(
        members=Count("memberships", filter=Q(memberships__status="approved"), distinct=True),
        pending=Count("memberships", filter=Q(memberships__status="pending"), distinct=True),
        item_total=Count("items", distinct=True),
        open_complaints=Count("complaints", filter=Q(complaints__status__in=["open", "in_review"]), distinct=True),
    )
    return render(request, "dashboard/manager_home.html", {"communities": communities})


@manager_required
def manager_community(request, pk):
    community = _managed_community(request, pk)
    members = community.memberships.filter(status="approved").select_related("user", "user__profile")
    pending = community.memberships.filter(status="pending").select_related("user")
    items = (
        Item.objects.filter(communities=community)
        .select_related("owner", "category")
        .annotate(
            times_lent=Count("requests", filter=Q(requests__status="completed"), distinct=True),
            owner_is_member=Exists(
                Membership.objects.filter(community=community, user_id=OuterRef("owner_id"), status="approved")
            ),
        )
    )
    item_ids = list(items.values_list("id", flat=True))
    # Complete history for the community's items - including bookings made by
    # members who have since left or been removed.
    activity = (
        BorrowRequest.objects.filter(item_id__in=item_ids)
        .select_related("item", "borrower", "item__owner")
        .order_by("-created_at")[:25]
    )
    stats = {
        "members": members.count(),
        "items": items.count(),
        "active_loans": BorrowRequest.objects.filter(item_id__in=item_ids, status__in=["borrowed", "return_pending"]).count(),
        "completed": BorrowRequest.objects.filter(item_id__in=item_ids, status="completed").count(),
    }
    complaints = community.complaints.select_related("complainant", "against_user")
    return render(
        request,
        "dashboard/manager_community.html",
        {
            "community": community,
            "members": members,
            "pending": pending,
            "items": items,
            "activity": activity,
            "stats": stats,
            "complaints": complaints,
        },
    )


@login_required
@require_POST
def manager_item_unlink(request, pk, item_id):
    """Moderation: stop sharing an item in this community (the owner's other
    communities and any existing bookings are not affected)."""
    community = get_object_or_404(Community, pk=pk, is_active=True)
    if community.manager_id != request.user.id and not request.user.is_staff:
        raise Http404()
    item = get_object_or_404(Item, pk=item_id, communities=community)
    item.communities.remove(community)
    messages.success(
        request,
        f'"{item.title}" was removed from {community.name}. Its owner can share it again if the issue is sorted out.',
    )
    return redirect("dashboard:manager_community", pk=community.pk)


@login_required
@require_POST
def membership_action(request, pk, action):
    membership = get_object_or_404(Membership.objects.select_related("community", "user"), pk=pk)
    community = membership.community
    if community.manager_id != request.user.id and not request.user.is_staff:
        raise Http404()
    if membership.user_id == community.manager_id and action in ("remove", "reject"):
        messages.error(request, "The community manager cannot be removed.")
    elif action == "approve" and membership.status in ("pending", "rejected", "removed"):
        membership.set_status("approved")
        messages.success(request, f"{membership.user.username} is now a member of {community.name}.")
    elif action == "reject" and membership.status == "pending":
        membership.set_status("rejected")
        messages.success(request, f"Request from {membership.user.username} rejected.")
    elif action == "remove" and membership.status == "approved":
        membership.set_status("removed")
        messages.success(request, f"{membership.user.username} was removed from {community.name}.")
    else:
        messages.error(request, "That action is not possible for this membership.")
    return redirect("dashboard:manager_community", pk=community.pk)


# ==========================================================================
# Administrator
# ==========================================================================
@staff_required
def admin_home(request):
    commission = Transaction.objects.filter(kind=Transaction.COMMISSION).aggregate(t=Sum("amount"))["t"] or 0
    volume = Transaction.objects.filter(kind=Transaction.PAYMENT).aggregate(t=Sum("amount"))["t"] or 0
    stats = {
        "users": User.objects.filter(is_staff=False).count(),
        "communities": Community.objects.count(),
        "items": Item.objects.count(),
        "requests": BorrowRequest.objects.count(),
        "active_loans": BorrowRequest.objects.filter(status__in=["borrowed", "return_pending"]).count(),
        "commission": commission,
        "volume": volume,
        "open_complaints": Complaint.objects.filter(status__in=["open", "in_review"]).count(),
    }
    status_counts = {row["status"]: row["n"] for row in BorrowRequest.objects.values("status").annotate(n=Count("id"))}
    status_rows = [(label, status_counts.get(code, 0), code) for code, label in BorrowRequest.STATUS_CHOICES]
    recent_txns = Transaction.objects.select_related("user", "request", "request__item")[:6]
    recent_complaints = Complaint.objects.select_related("complainant")[:5]
    top_communities = Community.objects.annotate(
        members=Count("memberships", filter=Q(memberships__status="approved"), distinct=True),
        item_total=Count("items", distinct=True),
    ).order_by("-members")[:5]
    return render(
        request,
        "dashboard/admin_home.html",
        {
            "stats": stats,
            "status_rows": status_rows,
            "max_status": max([r[1] for r in status_rows] + [1]),
            "recent_txns": recent_txns,
            "recent_complaints": recent_complaints,
            "top_communities": top_communities,
        },
    )


@staff_required
def admin_users(request):
    q = request.GET.get("q", "").strip()
    users = (
        User.objects.filter(is_staff=False)
        .select_related("profile")
        .annotate(item_total=Count("items", distinct=True), borrow_total=Count("borrow_requests", distinct=True))
        .order_by("-date_joined")
    )
    if q:
        users = users.filter(Q(username__icontains=q) | Q(email__icontains=q) | Q(first_name__icontains=q))
    return render(request, "dashboard/admin_users.html", {"users": users, "q": q})


@staff_required
@require_POST
def admin_user_toggle(request, pk):
    user = get_object_or_404(User, pk=pk, is_staff=False)
    user.is_active = not user.is_active
    user.save(update_fields=["is_active"])
    messages.success(request, f"{user.username} has been {'activated' if user.is_active else 'deactivated'}.")
    return redirect("dashboard:admin_users")


@staff_required
def admin_communities(request):
    communities = Community.objects.select_related("manager").annotate(
        members=Count("memberships", filter=Q(memberships__status="approved"), distinct=True),
        pending=Count("memberships", filter=Q(memberships__status="pending"), distinct=True),
        item_total=Count("items", distinct=True),
    )
    return render(request, "dashboard/admin_communities.html", {"communities": communities})


@staff_required
def admin_community_form(request, pk=None):
    community = get_object_or_404(Community, pk=pk) if pk else None
    form = CommunityAdminForm(request.POST or None, instance=community)
    if request.method == "POST" and form.is_valid():
        community = form.save()
        if community.manager:  # the manager is automatically an approved member
            m, _ = Membership.objects.get_or_create(user=community.manager, community=community)
            if m.status != "approved":
                m.set_status("approved")
        messages.success(request, f'Community "{community.name}" saved.')
        return redirect("dashboard:admin_communities")
    return render(
        request,
        "dashboard/admin_community_form.html",
        {"form": form, "community": community},
    )


@staff_required
def admin_items(request):
    q = request.GET.get("q", "").strip()
    items = Item.objects.select_related("owner", "category").annotate(
        times_lent=Count("requests", filter=Q(requests__status="completed"), distinct=True),
        complaint_total=Count("complaints", distinct=True),
    )
    if q:
        items = items.filter(Q(title__icontains=q) | Q(owner__username__icontains=q))
    return render(request, "dashboard/admin_items.html", {"items": items, "q": q})


@staff_required
@require_POST
def admin_item_toggle(request, pk):
    item = get_object_or_404(Item, pk=pk)
    item.is_hidden = not item.is_hidden
    item.save(update_fields=["is_hidden"])
    messages.success(request, f'"{item.title}" is now {"hidden from members" if item.is_hidden else "visible again"}.')
    return redirect("dashboard:admin_items")


@staff_required
def admin_bookings(request):
    status = request.GET.get("status", "")
    reqs = BorrowRequest.objects.select_related("item", "item__owner", "borrower")
    if status:
        reqs = reqs.filter(status=status)
    return render(
        request,
        "dashboard/admin_bookings.html",
        {"requests": reqs, "status": status, "status_choices": BorrowRequest.STATUS_CHOICES},
    )


@staff_required
def admin_transactions(request):
    kind = request.GET.get("kind", "")
    txns = Transaction.objects.select_related("user", "request", "request__item")
    if kind:
        txns = txns.filter(kind=kind)
    totals = {
        row["kind"]: row["t"] for row in Transaction.objects.values("kind").annotate(t=Sum("amount"))
    }
    return render(
        request,
        "dashboard/admin_transactions.html",
        {
            "txns": txns,
            "kind": kind,
            "kind_choices": Transaction.KIND_CHOICES,
            "commission": totals.get("commission", 0),
            "payments": totals.get("payment", 0),
            "payouts": totals.get("payout", 0),
            "refunds": totals.get("deposit_refund", 0),
            "booking_refunds": totals.get("booking_refund", 0),
            "forfeits": totals.get("deposit_forfeit", 0),
        },
    )


@staff_required
def admin_complaints(request):
    status = request.GET.get("status", "")
    complaints = Complaint.objects.select_related("complainant", "against_user", "community")
    if status:
        complaints = complaints.filter(status=status)
    return render(
        request,
        "dashboard/admin_complaints.html",
        {"complaints": complaints, "status": status, "status_choices": Complaint.STATUS_CHOICES},
    )


@staff_required
def admin_complaint_detail(request, pk):
    complaint = get_object_or_404(
        Complaint.objects.select_related("complainant", "against_user", "item", "request", "community"), pk=pk
    )
    form = ComplaintResponseForm(request.POST or None, instance=complaint)
    if request.method == "POST" and form.is_valid():
        form.save()
        messages.success(request, "Complaint updated.")
        return redirect("dashboard:admin_complaints")
    return render(request, "dashboard/admin_complaint_detail.html", {"complaint": complaint, "form": form})


@staff_required
def admin_categories(request):
    form = CategoryForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        form.save()
        messages.success(request, "Category added.")
        return redirect("dashboard:admin_categories")
    categories = Category.objects.annotate(item_total=Count("items"))
    return render(request, "dashboard/admin_categories.html", {"categories": categories, "form": form})


@staff_required
def admin_category_edit(request, pk):
    category = get_object_or_404(Category, pk=pk)
    form = CategoryForm(request.POST or None, instance=category)
    if request.method == "POST" and form.is_valid():
        form.save()
        messages.success(request, "Category updated.")
        return redirect("dashboard:admin_categories")
    return render(request, "dashboard/admin_category_edit.html", {"form": form, "category": category})


@staff_required
@require_POST
def admin_category_delete(request, pk):
    category = get_object_or_404(Category, pk=pk)
    if category.items.exists():
        messages.error(request, f'"{category.name}" still has items and cannot be deleted. Rename it instead.')
    else:
        category.delete()
        messages.success(request, "Category deleted.")
    return redirect("dashboard:admin_categories")

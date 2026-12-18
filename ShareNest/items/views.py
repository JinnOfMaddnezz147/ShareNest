from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.paginator import Paginator
from django.db.models import Count, Q
from django.http import Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.utils.http import url_has_allowed_host_and_scheme
from django.views.decorators.http import require_POST

from bookings.models import BorrowRequest
from communities.utils import user_communities
from core.constants import BLOCKING_STATUSES

from .forms import BrowseFilterForm, ItemForm
from .models import Category, Item
from .utils import can_view_item, visible_items


@login_required
def browse(request):
    form = BrowseFilterForm(request.GET or None)
    items = visible_items(request.user).select_related("category", "owner")
    data = form.cleaned_data if form.is_valid() else {}

    q = data.get("q")
    if q:
        items = items.filter(Q(title__icontains=q) | Q(description__icontains=q))
    if data.get("category"):
        items = items.filter(category_id=data["category"])
    if data.get("community"):
        items = items.filter(communities__id=data["community"])
    if data.get("fee") == "free":
        items = items.filter(borrow_fee=0, security_deposit=0)
    elif data.get("fee") == "paid":
        items = items.exclude(borrow_fee=0, security_deposit=0)

    # "Only available" is ON for a first visit (no filters in the URL) and
    # otherwise follows the checkbox: an unchecked box is simply absent from GET.
    submitted = set(request.GET) - {"page"}
    only_available = ("available" in request.GET) if submitted else True
    if only_available:
        items = items.filter(is_available=True)

    # Availability for a date range
    start, end = data.get("start"), data.get("end")
    if start and end and end >= start:
        blocked = BorrowRequest.objects.filter(
            status__in=BLOCKING_STATUSES, start_date__lte=end, end_date__gte=start
        ).values("item_id")
        items = items.exclude(id__in=blocked)
    elif start or end:
        messages.warning(request, "Please give both a start and an end date (end on/after start) to filter by dates.")

    items = items.distinct().order_by("-created_at")
    page = Paginator(items, 9).get_page(request.GET.get("page"))
    return render(
        request,
        "items/browse.html",
        {
            "page": page,
            "categories": Category.objects.all(),
            "communities": user_communities(request.user) if not request.user.is_staff else None,
            "only_available": only_available,
            "params": request.GET,
            "total": page.paginator.count,
        },
    )


@login_required
def item_detail(request, pk):
    item = get_object_or_404(Item.objects.select_related("category", "owner", "owner__profile"), pk=pk)
    if not can_view_item(request.user, item):
        raise Http404("This item is not shared in any of your communities.")
    is_owner = item.owner_id == request.user.id
    reviews = item.owner.reviews_received.filter(request__item=item).select_related("reviewer")
    can_request = (not is_owner) and (not request.user.is_staff) and item.is_available and not item.is_hidden
    return render(
        request,
        "items/detail.html",
        {
            "item": item,
            "is_owner": is_owner,
            "can_request": can_request,
            "booked": item.booked_ranges(),
            "reviews": reviews,
            "owner_rating": item.owner.profile.rating_summary(),
        },
    )


@login_required
def item_add(request):
    if not user_communities(request.user).exists():
        messages.warning(request, "Join a community first - items are shared inside communities.")
        return redirect("communities:list")
    form = ItemForm(request.POST or None, request.FILES or None, user=request.user)
    if request.method == "POST" and form.is_valid():
        item = form.save(commit=False)
        item.owner = request.user
        item.save()
        form.save_m2m()
        messages.success(request, f'"{item.title}" is now listed for sharing.')
        return redirect("items:detail", pk=item.pk)
    return render(request, "items/form.html", {"form": form, "title": "List an item"})


@login_required
def item_edit(request, pk):
    item = get_object_or_404(Item, pk=pk, owner=request.user)
    form = ItemForm(request.POST or None, request.FILES or None, instance=item, user=request.user)
    if request.method == "POST" and form.is_valid():
        form.save()
        messages.success(request, "Item updated.")
        return redirect("items:detail", pk=item.pk)
    return render(request, "items/form.html", {"form": form, "title": f"Edit: {item.title}", "item": item})


@login_required
def item_delete(request, pk):
    item = get_object_or_404(Item, pk=pk, owner=request.user)
    if item.requests.exists():
        messages.error(
            request,
            "This item has borrowing history so it can't be deleted. Mark it as unavailable instead.",
        )
        return redirect("items:detail", pk=pk)
    if request.method == "POST":
        title = item.title
        item.delete()
        messages.success(request, f'"{title}" was deleted.')
        return redirect("items:mine")
    return render(request, "items/confirm_delete.html", {"item": item})


@login_required
@require_POST
def item_toggle(request, pk):
    item = get_object_or_404(Item, pk=pk, owner=request.user)
    item.is_available = not item.is_available
    item.save(update_fields=["is_available"])
    messages.success(
        request,
        f'"{item.title}" is now {"available" if item.is_available else "marked unavailable"}.',
    )
    next_url = request.POST.get("next", "")
    if next_url and url_has_allowed_host_and_scheme(next_url, allowed_hosts={request.get_host()}):
        return redirect(next_url)
    return redirect("items:mine")


@login_required
def my_items(request):
    items = (
        Item.objects.filter(owner=request.user)
        .select_related("category")
        .annotate(
            pending_requests=Count("requests", filter=Q(requests__status="pending"), distinct=True),
            times_lent=Count("requests", filter=Q(requests__status="completed"), distinct=True),
        )
    )
    return render(request, "items/mine.html", {"items": items})

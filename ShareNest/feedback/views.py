from django.contrib import messages
from django.contrib.auth import get_user_model
from django.contrib.auth.decorators import login_required
from django.db.models import Q
from django.http import Http404
from django.shortcuts import get_object_or_404, redirect, render

from bookings.models import BorrowRequest
from communities.utils import user_communities
from items.utils import visible_items

from .forms import ComplaintForm, ManagerComplaintForm, ReviewForm
from .models import Complaint, Review

User = get_user_model()


@login_required
def review_create(request, request_id):
    req = get_object_or_404(BorrowRequest.objects.select_related("item", "item__owner", "borrower"), pk=request_id)
    is_owner = req.item.owner_id == request.user.id
    is_borrower = req.borrower_id == request.user.id
    if not (is_owner or is_borrower):
        raise Http404()
    if req.status != BorrowRequest.COMPLETED:
        messages.error(request, "You can review only after the borrowing is completed.")
        return redirect("bookings:detail", pk=req.pk)
    if Review.objects.filter(request=req, reviewer=request.user).exists():
        messages.info(request, "You have already reviewed this borrowing.")
        return redirect("bookings:detail", pk=req.pk)

    reviewee = req.borrower if is_owner else req.item.owner
    form = ReviewForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        review = form.save(commit=False)
        review.request = req
        review.reviewer = request.user
        review.reviewee = reviewee
        review.save()
        messages.success(request, "Thanks! Your review has been posted.")
        return redirect("bookings:detail", pk=req.pk)
    return render(request, "feedback/review_form.html", {"form": form, "req": req, "reviewee": reviewee, "is_owner": is_owner})


@login_required
def complaint_create(request):
    initial = {}
    extra_user = None
    if request.GET.get("item"):
        item = visible_items(request.user).filter(pk=request.GET["item"]).first()
        if item:
            initial.update(item=item.pk, category="item", subject=f"Issue with item: {item.title}", against_user=item.owner_id)
    if request.GET.get("request"):
        req = (
            BorrowRequest.objects.select_related("item", "item__owner", "borrower")
            .filter(pk=request.GET["request"])
            .filter(Q(borrower=request.user) | Q(item__owner=request.user))
            .first()
        )
        if req:
            counterparty = req.item.owner if req.borrower_id == request.user.id else req.borrower
            initial.update(
                request=req.pk, item=req.item_id, against_user=counterparty.pk, category="return",
                subject=f"Issue with booking #{req.pk} ({req.item.title})",
            )
            shared = user_communities(request.user).filter(pk__in=req.item.communities.values("pk")).first()
            if shared:
                initial["community"] = shared.pk
    if request.GET.get("user"):
        extra_user = User.objects.filter(pk=request.GET["user"], is_active=True).exclude(pk=request.user.pk).first()
        if extra_user:
            initial["against_user"] = extra_user.pk
            if "category" not in initial:
                initial.update(category="user", subject=f"Issue with member {extra_user.username}")

    form = ComplaintForm(request.POST or None, initial=initial, user=request.user, extra_user=extra_user)
    if request.method == "POST" and form.is_valid():
        complaint = form.save(commit=False)
        complaint.complainant = request.user
        if form.cleaned_data.get("community"):
            complaint.community = form.cleaned_data["community"]
        complaint.save()
        messages.success(request, "Your complaint has been submitted. The administrator will review it.")
        return redirect("feedback:complaint_detail", pk=complaint.pk)
    return render(request, "feedback/complaint_form.html", {"form": form})


@login_required
def my_complaints(request):
    complaints = Complaint.objects.filter(complainant=request.user).select_related("against_user", "item")
    return render(request, "feedback/my_complaints.html", {"complaints": complaints})


@login_required
def complaint_detail(request, pk):
    complaint = get_object_or_404(
        Complaint.objects.select_related("complainant", "against_user", "item", "request", "community"), pk=pk
    )
    is_manager = bool(complaint.community_id and complaint.community.manager_id == request.user.id)
    if not (complaint.complainant_id == request.user.id or request.user.is_staff or is_manager):
        raise Http404()
    manager_form = None
    if is_manager and not request.user.is_staff and complaint.complainant_id != request.user.id:
        if complaint.status in (Complaint.CLOSED,):
            manager_form = None
        else:
            manager_form = ManagerComplaintForm(
                request.POST or None, instance=complaint,
                initial={"status": complaint.status if complaint.status in ("in_review", "resolved") else "in_review"},
            )
            if request.method == "POST" and manager_form.is_valid():
                manager_form.save()
                messages.success(request, "Complaint updated.")
                return redirect("feedback:complaint_detail", pk=complaint.pk)
    return render(request, "feedback/complaint_detail.html", {"complaint": complaint, "manager_form": manager_form})

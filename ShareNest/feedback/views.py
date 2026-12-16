from django.contrib import messages
from django.contrib.auth import get_user_model
from django.contrib.auth.decorators import login_required
from django.http import Http404
from django.shortcuts import get_object_or_404, redirect, render

from bookings.models import BorrowRequest
from items.models import Item

from .forms import ComplaintForm, ReviewForm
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
    item = request_obj = against = None
    if request.GET.get("item"):
        item = Item.objects.filter(pk=request.GET["item"]).first()
        if item:
            initial.update(category="item", subject=f"Issue with item: {item.title}")
            against = item.owner
    if request.GET.get("request"):
        request_obj = BorrowRequest.objects.filter(pk=request.GET["request"]).first()
        if request_obj and request.user.id in (request_obj.borrower_id, request_obj.item.owner_id):
            item = request_obj.item
            against = request_obj.item.owner if request_obj.borrower_id == request.user.id else request_obj.borrower
            initial.update(category="return", subject=f"Issue with booking #{request_obj.pk} ({item.title})")
        else:
            request_obj = None
    if request.GET.get("user"):
        against = User.objects.filter(pk=request.GET["user"], is_active=True).first() or against
        if against and not item:
            initial.update(category="user", subject=f"Issue with member {against.username}")
    if against == request.user:
        against = None

    form = ComplaintForm(request.POST or None, initial=initial, user=request.user)
    if request.method == "POST" and form.is_valid():
        complaint = form.save(commit=False)
        complaint.complainant = request.user
        complaint.against_user = against
        complaint.item = item
        complaint.request = request_obj
        complaint.save()
        messages.success(request, "Your complaint has been submitted. The administrator will review it.")
        return redirect("feedback:complaint_detail", pk=complaint.pk)
    return render(request, "feedback/complaint_form.html", {"form": form, "against": against, "item": item, "request_obj": request_obj})


@login_required
def my_complaints(request):
    complaints = Complaint.objects.filter(complainant=request.user).select_related("against_user", "item")
    return render(request, "feedback/my_complaints.html", {"complaints": complaints})


@login_required
def complaint_detail(request, pk):
    complaint = get_object_or_404(Complaint.objects.select_related("complainant", "against_user", "item", "community"), pk=pk)
    is_manager = complaint.community_id and complaint.community.manager_id == request.user.id
    if not (complaint.complainant_id == request.user.id or request.user.is_staff or is_manager):
        raise Http404()
    return render(request, "feedback/complaint_detail.html", {"complaint": complaint})

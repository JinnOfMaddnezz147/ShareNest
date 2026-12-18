from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.db.models import Q, Sum
from django.http import Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.utils.http import url_has_allowed_host_and_scheme
from django.views.decorators.http import require_POST

from items.models import Item
from items.utils import visible_items

from . import services
from .forms import BorrowRequestForm, DummyPaymentForm, OwnerDecisionForm, ReturnCheckForm
from .models import BorrowRequest, Transaction


def _get_party_request(request, pk, as_owner=None):
    """Fetch a request the current user is part of (borrower or item owner)."""
    req = get_object_or_404(BorrowRequest.objects.select_related("item", "item__owner", "borrower"), pk=pk)
    is_owner = req.item.owner_id == request.user.id
    is_borrower = req.borrower_id == request.user.id
    if not (is_owner or is_borrower or request.user.is_staff):
        raise Http404()
    if as_owner is True and not is_owner:
        raise Http404()
    if as_owner is False and not is_borrower:
        raise Http404()
    return req


def _run(request, action, *args, success=""):
    try:
        action(*args)
    except services.BookingError as exc:
        messages.error(request, str(exc))
        return False
    if success:
        messages.success(request, success)
    return True


# --------------------------------------------------------------------------
# Borrower side
# --------------------------------------------------------------------------
@login_required
def request_item(request, item_id):
    item = get_object_or_404(Item, pk=item_id)
    if not visible_items(request.user).filter(pk=item.pk).exists():
        raise Http404()
    if item.owner_id == request.user.id:
        messages.error(request, "You cannot borrow your own item.")
        return redirect("items:detail", pk=item.pk)
    if not item.is_available:
        messages.error(request, "The owner has marked this item as unavailable.")
        return redirect("items:detail", pk=item.pk)

    form = BorrowRequestForm(request.POST or None, item=item)
    if request.method == "POST" and form.is_valid():
        req = form.save(commit=False)
        req.item = item
        req.borrower = request.user
        req.compute_money()
        req.save()
        messages.success(request, "Request sent! You will see the owner's decision under My Requests.")
        return redirect("bookings:detail", pk=req.pk)
    return render(request, "bookings/request_form.html", {"form": form, "item": item, "booked": item.booked_ranges()})


@login_required
def my_requests(request):
    status = request.GET.get("status", "")
    reqs = BorrowRequest.objects.filter(borrower=request.user).select_related("item", "item__owner")
    if status:
        reqs = reqs.filter(status=status)
    return render(
        request,
        "bookings/my_requests.html",
        {"requests": reqs, "status": status, "status_choices": BorrowRequest.STATUS_CHOICES},
    )


@login_required
def detail(request, pk):
    req = _get_party_request(request, pk)
    is_owner = req.item.owner_id == request.user.id
    is_borrower = req.borrower_id == request.user.id
    from feedback.models import Review

    my_review = Review.objects.filter(request=req, reviewer=request.user).first()
    other = req.borrower if is_owner else req.item.owner
    return render(
        request,
        "bookings/detail.html",
        {
            "req": req,
            "is_owner": is_owner,
            "is_borrower": is_borrower,
            "transactions": req.transactions.all(),
            "decision_form": OwnerDecisionForm(),
            "return_form": ReturnCheckForm(initial={"condition": "good"}),
            "my_review": my_review,
            "other_party": other,
            "can_review": req.status == BorrowRequest.COMPLETED and my_review is None and (is_owner or is_borrower),
        },
    )


@login_required
@require_POST
def cancel(request, pk):
    req = _get_party_request(request, pk)
    by_owner = req.item.owner_id == request.user.id
    if not by_owner and req.borrower_id != request.user.id:
        raise Http404()  # administrators can look but not cancel
    note = " The amount you paid has been refunded (simulated)." if req.status == BorrowRequest.PAID else ""
    if by_owner:
        note = " The dates are free for other borrowers again."
    _run(request, services.cancel, req, by_owner, success="Booking cancelled." + note)
    return redirect("bookings:detail", pk=pk)


@login_required
def pay(request, pk):
    req = _get_party_request(request, pk, as_owner=False)
    if req.status != BorrowRequest.APPROVED or not req.needs_payment:
        messages.error(request, "Nothing to pay for this booking right now.")
        return redirect("bookings:detail", pk=pk)
    form = DummyPaymentForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        if _run(request, services.pay, req, success="Payment successful (simulated). Arrange the handover with the owner."):
            return redirect("bookings:detail", pk=pk)
    return render(request, "bookings/pay.html", {"req": req, "form": form})


@login_required
@require_POST
def mark_returned(request, pk):
    req = _get_party_request(request, pk, as_owner=False)
    _run(request, services.mark_returned, req, success="Marked as returned. The owner will now check the item.")
    return redirect("bookings:detail", pk=pk)


# --------------------------------------------------------------------------
# Owner side
# --------------------------------------------------------------------------
@login_required
def incoming(request):
    status = request.GET.get("status", "")
    reqs = BorrowRequest.objects.filter(item__owner=request.user).select_related("item", "borrower")
    if status:
        reqs = reqs.filter(status=status)
    return render(
        request,
        "bookings/incoming.html",
        {"requests": reqs, "status": status, "status_choices": BorrowRequest.STATUS_CHOICES},
    )


@login_required
@require_POST
def decide(request, pk, decision):
    req = _get_party_request(request, pk, as_owner=True)
    note = request.POST.get("owner_note", "").strip()
    if decision == "approve":
        _run(request, services.approve, req, note, success="Request approved. The borrower has been told to proceed.")
    elif decision == "reject":
        _run(request, services.reject, req, note, success="Request rejected.")
    else:
        raise Http404()
    next_url = request.POST.get("next", "")
    if next_url and url_has_allowed_host_and_scheme(next_url, allowed_hosts={request.get_host()}):
        return redirect(next_url)
    return redirect("bookings:detail", pk=pk)


@login_required
@require_POST
def hand_over(request, pk):
    req = _get_party_request(request, pk, as_owner=True)
    _run(request, services.hand_over, req, success="Item marked as handed over. Availability updated: it is now on loan.")
    return redirect("bookings:detail", pk=pk)


@login_required
@require_POST
def confirm_return(request, pk):
    req = _get_party_request(request, pk, as_owner=True)
    form = ReturnCheckForm(request.POST)
    if form.is_valid():
        _run(
            request,
            services.confirm_return,
            req,
            form.cleaned_data["condition"],
            form.cleaned_data["note"],
            success="Return confirmed. The borrowing is complete and the deposit has been settled (simulated).",
        )
    else:
        messages.error(request, " ".join(e for errs in form.errors.values() for e in errs))
    return redirect("bookings:detail", pk=pk)


# --------------------------------------------------------------------------
# History & transactions
# --------------------------------------------------------------------------
@login_required
def history(request):
    """Borrowing history: everything the user borrowed or lent that is finished."""
    done = ["completed", "rejected", "cancelled"]
    borrowed = BorrowRequest.objects.filter(borrower=request.user, status__in=done).select_related("item", "item__owner")
    lent = BorrowRequest.objects.filter(item__owner=request.user, status__in=done).select_related("item", "borrower")
    active = (
        BorrowRequest.objects.filter(Q(borrower=request.user) | Q(item__owner=request.user))
        .exclude(status__in=done)
        .select_related("item", "item__owner", "borrower")
    )
    return render(request, "bookings/history.html", {"borrowed": borrowed, "lent": lent, "active": active})


@login_required
def my_transactions(request):
    txns = Transaction.objects.filter(user=request.user).select_related("request", "request__item")
    paid = txns.filter(kind=Transaction.PAYMENT).aggregate(t=Sum("amount"))["t"] or 0
    received = (
        txns.filter(kind__in=[Transaction.OWNER_PAYOUT, Transaction.DEPOSIT_FORFEIT]).aggregate(t=Sum("amount"))["t"] or 0
    )
    refunded = (
        txns.filter(kind__in=[Transaction.DEPOSIT_REFUND, Transaction.BOOKING_REFUND]).aggregate(t=Sum("amount"))["t"] or 0
    )
    return render(
        request,
        "bookings/transactions.html",
        {"txns": txns, "paid": paid, "received": received, "refunded": refunded},
    )

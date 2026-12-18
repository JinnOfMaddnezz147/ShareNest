"""Business logic for the borrowing life cycle and the simulated payment ledger.

Kept out of views so it is easy to read (and to explain in a viva!).
"""
from django.conf import settings
from django.db import transaction
from django.utils import timezone

from .models import BorrowRequest, Transaction


class BookingError(Exception):
    """Raised when an action is not allowed in the request's current state."""


@transaction.atomic
def approve(req, note=""):
    req = BorrowRequest.objects.select_for_update().get(pk=req.pk)
    if req.status != BorrowRequest.PENDING:
        raise BookingError("This request has already been handled.")
    if not req.item.is_free_for(req.start_date, req.end_date, exclude_request_id=req.pk):
        raise BookingError("These dates now clash with another approved booking.")
    req.status = BorrowRequest.APPROVED
    req.owner_note = note
    req.decided_at = timezone.now()
    req.save()
    # Any other pending request for overlapping dates can no longer be satisfied;
    # leave them pending so the owner can reject them explicitly (they will fail
    # the clash check if approved).
    return req


@transaction.atomic
def reject(req, note=""):
    req = BorrowRequest.objects.select_for_update().get(pk=req.pk)
    if req.status != BorrowRequest.PENDING:
        raise BookingError("This request has already been handled.")
    req.status = BorrowRequest.REJECTED
    req.owner_note = note
    req.decided_at = timezone.now()
    req.save()
    return req


@transaction.atomic
def cancel(req, by_owner=False):
    """Cancel a booking before handover.

    The borrower may cancel while it is pending, approved or paid. The owner
    may only cancel an *approved, still unpaid* booking - this frees the dates
    when a borrower never pays - and cannot cancel after money has been paid.
    """
    req = BorrowRequest.objects.select_for_update().get(pk=req.pk)
    if req.status not in (BorrowRequest.PENDING, BorrowRequest.APPROVED, BorrowRequest.PAID):
        raise BookingError("This booking can no longer be cancelled.")
    if by_owner and req.status != BorrowRequest.APPROVED:
        raise BookingError("Owners can cancel only approved bookings that have not been paid yet.")
    was_paid = req.status == BorrowRequest.PAID
    req.status = BorrowRequest.CANCELLED
    req.save()
    if was_paid:
        # Simulated full refund of everything the borrower paid (fee + deposit).
        # Recorded as its own kind so "deposits refunded" totals stay accurate.
        Transaction.objects.create(
            request=req,
            user=req.borrower,
            kind=Transaction.BOOKING_REFUND,
            amount=req.amount_to_pay,
            note="Booking cancelled - full refund (fee + deposit)",
        )
    return req


@transaction.atomic
def pay(req):
    """Simulated payment: records a ledger entry, nothing is charged."""
    req = BorrowRequest.objects.select_for_update().get(pk=req.pk)
    if req.status != BorrowRequest.APPROVED:
        raise BookingError("Payment is only possible for approved requests.")
    if not req.needs_payment:
        raise BookingError("This is a free borrowing - no payment needed.")
    req.status = BorrowRequest.PAID
    req.paid_at = timezone.now()
    req.save()
    Transaction.objects.create(
        request=req,
        user=req.borrower,
        kind=Transaction.PAYMENT,
        amount=req.amount_to_pay,
        note=f"Fee {req.fee_total} + refundable deposit {req.deposit_amount}",
    )
    return req


@transaction.atomic
def hand_over(req):
    """Owner confirms the item has been given to the borrower."""
    req = BorrowRequest.objects.select_for_update().get(pk=req.pk)
    ready = (req.status == BorrowRequest.PAID) or (
        req.status == BorrowRequest.APPROVED and not req.needs_payment
    )
    if not ready:
        if req.status == BorrowRequest.APPROVED:
            raise BookingError("The borrower has not paid yet.")
        raise BookingError("This booking is not ready for handover.")
    req.status = BorrowRequest.BORROWED
    req.handed_over_at = timezone.now()
    req.save()
    return req


@transaction.atomic
def mark_returned(req):
    """Borrower says they have returned the item."""
    req = BorrowRequest.objects.select_for_update().get(pk=req.pk)
    if req.status != BorrowRequest.BORROWED:
        raise BookingError("Only borrowed items can be returned.")
    req.status = BorrowRequest.RETURN_PENDING
    req.return_marked_at = timezone.now()
    req.save()
    return req


@transaction.atomic
def confirm_return(req, condition, note=""):
    """Owner checks the item. Settles the simulated money:

    * paid fee -> 10% commission to platform, rest paid out to owner
    * deposit  -> refunded to borrower if good, paid to owner if damaged
    """
    req = BorrowRequest.objects.select_for_update().get(pk=req.pk)
    if req.status != BorrowRequest.RETURN_PENDING:
        raise BookingError("The borrower has not marked this item as returned yet.")
    req.return_condition = condition
    req.return_note = note
    req.status = BorrowRequest.COMPLETED
    req.completed_at = timezone.now()

    if req.fee_total > 0:
        Transaction.objects.create(
            request=req, user=None, kind=Transaction.COMMISSION, amount=req.commission_amount,
            note=f"{int(settings.COMMISSION_RATE * 100)}% of fee {req.fee_total}",
        )
        Transaction.objects.create(
            request=req, user=req.owner, kind=Transaction.OWNER_PAYOUT, amount=req.owner_earning,
            note="Borrowing fee after platform commission",
        )
    else:
        req.commission_amount = 0  # free borrowing -> no commission

    if req.deposit_amount > 0:
        if condition == BorrowRequest.GOOD:
            Transaction.objects.create(
                request=req, user=req.borrower, kind=Transaction.DEPOSIT_REFUND, amount=req.deposit_amount,
                note="Security deposit refunded",
            )
        else:
            Transaction.objects.create(
                request=req, user=req.owner, kind=Transaction.DEPOSIT_FORFEIT, amount=req.deposit_amount,
                note="Deposit kept by owner: " + (note or "item damaged"),
            )
    req.save()
    return req

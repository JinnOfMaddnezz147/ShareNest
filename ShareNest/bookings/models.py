import uuid
from decimal import ROUND_HALF_UP, Decimal

from django.conf import settings
from django.db import models
from django.utils import timezone

from items.models import Item


class BorrowRequest(models.Model):
    """One booking. Life cycle:

    pending -> approved -> (paid, if fee/deposit) -> borrowed -> return_pending -> completed
             \\-> rejected                \\-> cancelled (by borrower, before handover)
    """

    PENDING = "pending"
    APPROVED = "approved"
    REJECTED = "rejected"
    CANCELLED = "cancelled"
    PAID = "paid"
    BORROWED = "borrowed"
    RETURN_PENDING = "return_pending"
    COMPLETED = "completed"
    STATUS_CHOICES = [
        (PENDING, "Pending owner decision"),
        (APPROVED, "Approved"),
        (REJECTED, "Rejected"),
        (CANCELLED, "Cancelled"),
        (PAID, "Paid - awaiting handover"),
        (BORROWED, "Borrowed"),
        (RETURN_PENDING, "Returned - awaiting owner check"),
        (COMPLETED, "Completed"),
    ]

    GOOD = "good"
    DAMAGED = "damaged"
    CONDITION_CHOICES = [(GOOD, "Returned in good condition"), (DAMAGED, "Damaged / not as expected")]

    item = models.ForeignKey(Item, on_delete=models.PROTECT, related_name="requests")
    borrower = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="borrow_requests")
    start_date = models.DateField()
    end_date = models.DateField()
    message = models.TextField(blank=True, help_text="Optional note to the owner.")
    status = models.CharField(max_length=15, choices=STATUS_CHOICES, default=PENDING)

    # money snapshot taken when the request is made (owner may edit prices later)
    fee_total = models.DecimalField(max_digits=10, decimal_places=2, default=0)
    deposit_amount = models.DecimalField(max_digits=10, decimal_places=2, default=0)
    commission_amount = models.DecimalField(max_digits=10, decimal_places=2, default=0)

    owner_note = models.TextField(blank=True)
    return_condition = models.CharField(max_length=10, choices=CONDITION_CHOICES, blank=True)
    return_note = models.TextField(blank=True)

    created_at = models.DateTimeField(auto_now_add=True)
    decided_at = models.DateTimeField(null=True, blank=True)
    paid_at = models.DateTimeField(null=True, blank=True)
    handed_over_at = models.DateTimeField(null=True, blank=True)
    return_marked_at = models.DateTimeField(null=True, blank=True)
    completed_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return f"#{self.pk} {self.item} -> {self.borrower}"

    # ---- helpers ---------------------------------------------------------
    @property
    def owner(self):
        return self.item.owner

    @property
    def days(self):
        return (self.end_date - self.start_date).days + 1

    @property
    def needs_payment(self):
        return self.fee_total > 0 or self.deposit_amount > 0

    @property
    def amount_to_pay(self):
        return self.fee_total + self.deposit_amount

    @property
    def is_overdue(self):
        return self.status == self.BORROWED and self.end_date < timezone.localdate()

    @property
    def owner_earning(self):
        return self.fee_total - self.commission_amount

    def progress_steps(self):
        """[(label, state)] for the progress bar; state is done / current / todo / failed."""
        steps = ["Requested", "Approved"]
        order = {self.PENDING: 0, self.APPROVED: 1}
        if self.needs_payment:
            steps.append("Paid")
            order[self.PAID] = 2
        steps += ["Borrowed", "Returned", "Completed"]
        base = len(steps) - 3
        order.update({self.BORROWED: base, self.RETURN_PENDING: base + 1, self.COMPLETED: base + 2})
        if self.status in (self.REJECTED, self.CANCELLED):
            label = "Rejected" if self.status == self.REJECTED else "Cancelled"
            return [("Requested", "done"), (label, "failed")]
        current = order.get(self.status, 0)
        result = []
        for i, label in enumerate(steps):
            if self.status == self.COMPLETED or i < current:
                state = "done"
            elif i == current:
                state = "current"
            else:
                state = "todo"
            result.append((label, state))
        return result

    def compute_money(self):
        """Fill fee/deposit/commission snapshot from the item's current prices."""
        self.fee_total = (self.item.borrow_fee * self.days).quantize(Decimal("0.01"))
        self.deposit_amount = self.item.security_deposit
        self.commission_amount = (self.fee_total * settings.COMMISSION_RATE).quantize(
            Decimal("0.01"), rounding=ROUND_HALF_UP
        )


class Transaction(models.Model):
    """Simulated payment ledger. No real money moves - these are just records."""

    PAYMENT = "payment"
    COMMISSION = "commission"
    OWNER_PAYOUT = "payout"
    DEPOSIT_REFUND = "deposit_refund"
    DEPOSIT_FORFEIT = "deposit_forfeit"
    BOOKING_REFUND = "booking_refund"
    KIND_CHOICES = [
        (PAYMENT, "Borrower payment (fee + deposit)"),
        (COMMISSION, "Platform commission (10% of fee)"),
        (OWNER_PAYOUT, "Payout to owner"),
        (DEPOSIT_REFUND, "Deposit refunded to borrower"),
        (DEPOSIT_FORFEIT, "Deposit paid to owner (damage)"),
        (BOOKING_REFUND, "Booking cancelled - full refund"),
    ]

    request = models.ForeignKey(BorrowRequest, on_delete=models.CASCADE, related_name="transactions")
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="transactions",
        help_text="User the money came from / went to. Empty for the platform.",
    )
    kind = models.CharField(max_length=16, choices=KIND_CHOICES)
    amount = models.DecimalField(max_digits=10, decimal_places=2)
    reference = models.CharField(max_length=24, unique=True, editable=False)
    note = models.CharField(max_length=200, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at", "-id"]

    def __str__(self):
        return f"{self.reference} {self.kind} {self.amount}"

    def save(self, *args, **kwargs):
        if not self.reference:
            self.reference = "SN" + uuid.uuid4().hex[:10].upper()
        super().save(*args, **kwargs)

    @property
    def is_credit_to_user(self):
        """True when money flows TO the user (refund, payout)."""
        return self.kind in (self.OWNER_PAYOUT, self.DEPOSIT_REFUND, self.DEPOSIT_FORFEIT, self.BOOKING_REFUND)

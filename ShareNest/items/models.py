from decimal import Decimal

from django.conf import settings
from django.core.validators import MinValueValidator
from django.db import models
from django.utils import timezone

from core.constants import BLOCKING_STATUSES


class Category(models.Model):
    name = models.CharField(max_length=60, unique=True)
    icon = models.CharField(max_length=40, default="bi-box-seam", help_text="Bootstrap icon class, e.g. bi-tools")

    class Meta:
        ordering = ["name"]
        verbose_name_plural = "categories"

    def __str__(self):
        return self.name


class Item(models.Model):
    NEW = "new"
    GOOD = "good"
    FAIR = "fair"
    CONDITION_CHOICES = [(NEW, "Like new"), (GOOD, "Good"), (FAIR, "Fair / well used")]

    owner = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="items")
    title = models.CharField(max_length=120)
    description = models.TextField()
    category = models.ForeignKey(Category, on_delete=models.PROTECT, related_name="items")
    condition = models.CharField(max_length=5, choices=CONDITION_CHOICES, default=GOOD)
    image = models.ImageField(upload_to="items/", blank=True, null=True)
    communities = models.ManyToManyField(
        "communities.Community", related_name="items", help_text="Only members of these communities can see the item."
    )
    borrow_fee = models.DecimalField(
        "Borrowing fee (per day)",
        max_digits=8,
        decimal_places=2,
        default=Decimal("0.00"),
        validators=[MinValueValidator(Decimal("0.00"))],
        help_text="Leave 0 to lend for free.",
    )
    security_deposit = models.DecimalField(
        "Refundable security deposit",
        max_digits=8,
        decimal_places=2,
        default=Decimal("0.00"),
        validators=[MinValueValidator(Decimal("0.00"))],
        help_text="Optional. Refunded when the item is returned in good condition.",
    )
    is_available = models.BooleanField("Available for borrowing", default=True)
    is_hidden = models.BooleanField(default=False, help_text="Hidden by the administrator.")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return self.title

    # ---- pricing -------------------------------------------------------
    @property
    def is_free(self):
        return self.borrow_fee == 0 and self.security_deposit == 0

    @property
    def requires_payment(self):
        return not self.is_free

    # ---- availability --------------------------------------------------
    def conflicts(self, start, end, exclude_request_id=None):
        """Requests that already reserve this item inside [start, end]."""
        qs = self.requests.filter(status__in=BLOCKING_STATUSES, start_date__lte=end, end_date__gte=start)
        if exclude_request_id:
            qs = qs.exclude(pk=exclude_request_id)
        return qs

    def is_free_for(self, start, end, exclude_request_id=None):
        return not self.conflicts(start, end, exclude_request_id).exists()

    def booked_ranges(self):
        """Upcoming / current reservations (shown on the item page)."""
        today = timezone.localdate()
        return self.requests.filter(status__in=BLOCKING_STATUSES, end_date__gte=today).order_by("start_date")

    @property
    def currently_on_loan(self):
        return self.requests.filter(status__in=["borrowed", "return_pending"]).exists()

    @property
    def availability_label(self):
        if self.is_hidden:
            return "Hidden"
        if not self.is_available:
            return "Unavailable"
        if self.currently_on_loan:
            return "On loan"
        return "Available"

    @property
    def availability_color(self):
        return {"Available": "success", "On loan": "warning"}.get(self.availability_label, "secondary")

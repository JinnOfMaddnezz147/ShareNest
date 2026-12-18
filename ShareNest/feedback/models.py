from django.conf import settings
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models


class Review(models.Model):
    """Rating + review given by one party of a completed borrowing to the other."""

    request = models.ForeignKey("bookings.BorrowRequest", on_delete=models.CASCADE, related_name="reviews")
    reviewer = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="reviews_given")
    reviewee = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="reviews_received")
    rating = models.PositiveSmallIntegerField(validators=[MinValueValidator(1), MaxValueValidator(5)])
    comment = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        unique_together = ("request", "reviewer")
        ordering = ["-created_at"]

    def __str__(self):
        return f"{self.reviewer} -> {self.reviewee}: {self.rating}/5"

    @property
    def as_lender(self):
        """True when the reviewee was the lender in this borrowing."""
        return self.request.item.owner_id == self.reviewee_id


class Complaint(models.Model):
    OPEN = "open"
    IN_REVIEW = "in_review"
    RESOLVED = "resolved"
    CLOSED = "closed"
    STATUS_CHOICES = [
        (OPEN, "Open"),
        (IN_REVIEW, "In review"),
        (RESOLVED, "Resolved"),
        (CLOSED, "Closed"),
    ]

    CATEGORY_CHOICES = [
        ("item", "Problem with an item / listing"),
        ("user", "Problem with another member"),
        ("payment", "Payment or deposit issue"),
        ("return", "Return / damage dispute"),
        ("community", "Community related issue"),
        ("other", "Other"),
    ]

    complainant = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="complaints_made")
    category = models.CharField(max_length=10, choices=CATEGORY_CHOICES, default="other")
    subject = models.CharField(max_length=140)
    description = models.TextField()
    against_user = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="complaints_against"
    )
    item = models.ForeignKey("items.Item", null=True, blank=True, on_delete=models.SET_NULL, related_name="complaints")
    request = models.ForeignKey(
        "bookings.BorrowRequest", null=True, blank=True, on_delete=models.SET_NULL, related_name="complaints"
    )
    community = models.ForeignKey(
        "communities.Community", null=True, blank=True, on_delete=models.SET_NULL, related_name="complaints"
    )
    status = models.CharField(max_length=10, choices=STATUS_CHOICES, default=OPEN)
    manager_note = models.TextField(
        blank=True, help_text="Comment from the Community Manager who handles the tagged community."
    )
    admin_response = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return f"#{self.pk} {self.subject}"

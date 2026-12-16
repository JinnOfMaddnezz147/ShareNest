from django.conf import settings
from django.db import models
from django.utils import timezone


class Community(models.Model):
    """A neighbourhood / campus / group in which people share items."""

    name = models.CharField(max_length=120, unique=True)
    description = models.TextField(blank=True)
    location = models.CharField(max_length=160, blank=True)
    manager = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="managed_communities",
        help_text="Community Manager who approves members and monitors activity.",
    )
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["name"]
        verbose_name_plural = "communities"

    def __str__(self):
        return self.name

    @property
    def member_count(self):
        return self.memberships.filter(status="approved").count()

    @property
    def pending_count(self):
        return self.memberships.filter(status="pending").count()


class Membership(models.Model):
    PENDING = "pending"
    APPROVED = "approved"
    REJECTED = "rejected"
    REMOVED = "removed"
    STATUS_CHOICES = [
        (PENDING, "Pending approval"),
        (APPROVED, "Member"),
        (REJECTED, "Rejected"),
        (REMOVED, "Removed / left"),
    ]

    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="memberships")
    community = models.ForeignKey(Community, on_delete=models.CASCADE, related_name="memberships")
    status = models.CharField(max_length=10, choices=STATUS_CHOICES, default=PENDING)
    requested_at = models.DateTimeField(auto_now_add=True)
    decided_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        unique_together = ("user", "community")
        ordering = ["-requested_at"]

    def __str__(self):
        return f"{self.user} @ {self.community} ({self.status})"

    def set_status(self, status):
        self.status = status
        self.decided_at = timezone.now()
        self.save(update_fields=["status", "decided_at"])

from django import forms
from django.contrib.auth import get_user_model
from django.db.models import Q

from bookings.models import BorrowRequest
from communities.models import Community
from communities.utils import user_communities
from core.forms import BootstrapFormMixin

from items.models import Item
from items.utils import visible_items

from .models import Complaint, Review

User = get_user_model()


class ReviewForm(BootstrapFormMixin, forms.ModelForm):
    rating = forms.TypedChoiceField(
        choices=[(5, "5 - Excellent"), (4, "4 - Good"), (3, "3 - Okay"), (2, "2 - Poor"), (1, "1 - Very bad")],
        coerce=int,
        initial=5,
    )

    class Meta:
        model = Review
        fields = ["rating", "comment"]
        widgets = {"comment": forms.Textarea(attrs={"rows": 3, "placeholder": "Share your experience (optional)"})}


class ComplaintForm(BootstrapFormMixin, forms.ModelForm):
    class Meta:
        model = Complaint
        fields = ["category", "subject", "description", "item", "request", "against_user", "community"]
        widgets = {"description": forms.Textarea(attrs={"rows": 5})}
        labels = {
            "community": "Related community (optional)",
            "item": "Related item (optional)",
            "request": "Related booking (optional)",
            "against_user": "Complaint against (optional)",
        }

    def __init__(self, *args, user=None, extra_user=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.user = user
        none = Community.objects.none()
        self.fields["community"].queryset = user_communities(user) if user else none
        for name in ("community", "item", "request", "against_user"):
            self.fields[name].required = False
        if not user:
            for name, model in (("item", Item), ("request", BorrowRequest), ("against_user", User)):
                self.fields[name].queryset = model.objects.none()
            return
        self.fields["item"].queryset = visible_items(user)
        bookings = BorrowRequest.objects.filter(Q(borrower=user) | Q(item__owner=user)).select_related("item", "borrower", "item__owner")
        self.fields["request"].queryset = bookings
        self.fields["request"].label_from_instance = (
            lambda r: f"#{r.pk} {r.item.title} ({r.borrower.username} \u2192 {r.item.owner.username})"
        )
        mates = User.objects.filter(
            memberships__status="approved",
            memberships__community__in=user_communities(user),
        )
        parties = User.objects.filter(Q(borrow_requests__item__owner=user) | Q(items__requests__borrower=user))
        ids = set(mates.values_list("pk", flat=True)) | set(parties.values_list("pk", flat=True))
        if extra_user:
            ids.add(extra_user.pk)
        ids.discard(user.pk)
        self.fields["against_user"].queryset = User.objects.filter(pk__in=ids, is_active=True).order_by("username")
        self.fields["against_user"].label_from_instance = lambda u: f"{u.get_full_name() or u.username} (@{u.username})"

    def clean(self):
        data = super().clean()
        user = self.user
        if user and data.get("against_user") == user:
            self.add_error("against_user", "You cannot file a complaint against yourself.")
        if data.get("request") and not data.get("item"):
            data["item"] = data["request"].item
        # Tag the community automatically when a booking / item points to one.
        if user and not data.get("community"):
            item = data.get("item") or (data.get("request").item if data.get("request") else None)
            if item:
                shared = user_communities(user).filter(pk__in=item.communities.values("pk")).first()
                if shared:
                    data["community"] = shared
        return data


class ManagerComplaintForm(BootstrapFormMixin, forms.ModelForm):
    """What a Community Manager may change on a complaint tagged to their community."""

    status = forms.ChoiceField(choices=[(Complaint.IN_REVIEW, "In review"), (Complaint.RESOLVED, "Resolved")])

    class Meta:
        model = Complaint
        fields = ["status", "manager_note"]
        widgets = {"manager_note": forms.Textarea(attrs={"rows": 3})}
        labels = {"manager_note": "Manager comment"}


class ComplaintResponseForm(BootstrapFormMixin, forms.ModelForm):
    class Meta:
        model = Complaint
        fields = ["status", "admin_response"]
        widgets = {"admin_response": forms.Textarea(attrs={"rows": 3})}
        labels = {"admin_response": "Response / action taken"}

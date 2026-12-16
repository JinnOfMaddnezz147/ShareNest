from django import forms

from communities.utils import user_communities
from core.forms import BootstrapFormMixin

from .models import Complaint, Review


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
        fields = ["category", "subject", "description", "community"]
        widgets = {"description": forms.Textarea(attrs={"rows": 5})}
        labels = {"community": "Related community (optional)"}

    def __init__(self, *args, user=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["community"].queryset = user_communities(user) if user else self.fields["community"].queryset.none()
        self.fields["community"].required = False


class ComplaintResponseForm(BootstrapFormMixin, forms.ModelForm):
    class Meta:
        model = Complaint
        fields = ["status", "admin_response"]
        widgets = {"admin_response": forms.Textarea(attrs={"rows": 3})}
        labels = {"admin_response": "Response / action taken"}

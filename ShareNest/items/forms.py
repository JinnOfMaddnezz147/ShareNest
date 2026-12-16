from django import forms

from communities.utils import user_communities
from core.forms import BootstrapFormMixin

from .models import Item


class ItemForm(BootstrapFormMixin, forms.ModelForm):
    class Meta:
        model = Item
        fields = [
            "title",
            "category",
            "description",
            "condition",
            "image",
            "communities",
            "borrow_fee",
            "security_deposit",
            "is_available",
        ]
        widgets = {
            "description": forms.Textarea(attrs={"rows": 4}),
            "communities": forms.CheckboxSelectMultiple(),
        }
        labels = {"communities": "Share in these communities"}

    def __init__(self, *args, user=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.user = user
        qs = user_communities(user) if user else self.fields["communities"].queryset.none()
        # keep communities the item is already shared in (even if user left one)
        if self.instance.pk:
            qs = qs | self.instance.communities.all()
        self.fields["communities"].queryset = qs.distinct()
        self.fields["communities"].required = True
        self.fields["borrow_fee"].widget.attrs.update({"min": "0", "step": "0.5"})
        self.fields["security_deposit"].widget.attrs.update({"min": "0", "step": "1"})

    def clean_image(self):
        image = self.cleaned_data.get("image")
        if image and hasattr(image, "size") and image.size > 3 * 1024 * 1024:
            raise forms.ValidationError("Image must be smaller than 3 MB.")
        return image


class BrowseFilterForm(forms.Form):
    """GET form used for searching items (not saved anywhere)."""

    q = forms.CharField(required=False)
    category = forms.IntegerField(required=False)
    community = forms.IntegerField(required=False)
    fee = forms.ChoiceField(required=False, choices=[("", "Any"), ("free", "Free"), ("paid", "Paid")])
    available = forms.ChoiceField(required=False, choices=[("1", "Available only"), ("", "Show all")])
    start = forms.DateField(required=False)
    end = forms.DateField(required=False)

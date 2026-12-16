from django import forms
from django.contrib.auth import get_user_model

from communities.models import Community
from core.forms import BootstrapFormMixin
from items.models import Category

User = get_user_model()


class CommunityAdminForm(BootstrapFormMixin, forms.ModelForm):
    class Meta:
        model = Community
        fields = ["name", "location", "description", "manager", "is_active"]
        widgets = {"description": forms.Textarea(attrs={"rows": 3})}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["manager"].queryset = User.objects.filter(is_active=True, is_staff=False).order_by("username")
        self.fields["manager"].label_from_instance = lambda u: f"{u.get_full_name() or u.username} ({u.username})"
        # is_active checkbox styling
        self.fields["is_active"].widget.attrs["class"] = "form-check-input"


class CategoryForm(BootstrapFormMixin, forms.ModelForm):
    class Meta:
        model = Category
        fields = ["name", "icon"]

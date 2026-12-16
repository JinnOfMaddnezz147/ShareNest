from django import forms
from django.utils import timezone

from core.forms import BootstrapFormMixin

from .models import BorrowRequest


class BorrowRequestForm(BootstrapFormMixin, forms.ModelForm):
    class Meta:
        model = BorrowRequest
        fields = ["start_date", "end_date", "message"]
        widgets = {
            "start_date": forms.DateInput(attrs={"type": "date"}),
            "end_date": forms.DateInput(attrs={"type": "date"}),
            "message": forms.Textarea(attrs={"rows": 3, "placeholder": "Tell the owner why you need it (optional)"}),
        }

    def __init__(self, *args, item=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.item = item
        today = timezone.localdate().isoformat()
        self.fields["start_date"].widget.attrs["min"] = today
        self.fields["end_date"].widget.attrs["min"] = today

    def clean(self):
        data = super().clean()
        start, end = data.get("start_date"), data.get("end_date")
        if start and end:
            if start < timezone.localdate():
                self.add_error("start_date", "Start date cannot be in the past.")
            if end < start:
                self.add_error("end_date", "End date must be on or after the start date.")
            elif (end - start).days > 60:
                self.add_error("end_date", "You can borrow an item for at most 60 days.")
            elif self.item and not self.item.is_free_for(start, end):
                raise forms.ValidationError(
                    "The item is already booked for some of these dates. Check the booked dates shown on the item page."
                )
        return data


class OwnerDecisionForm(BootstrapFormMixin, forms.Form):
    owner_note = forms.CharField(
        required=False, label="Note to borrower", widget=forms.Textarea(attrs={"rows": 2})
    )


class ReturnCheckForm(BootstrapFormMixin, forms.Form):
    condition = forms.ChoiceField(choices=BorrowRequest.CONDITION_CHOICES, label="Condition of returned item")
    note = forms.CharField(
        required=False, label="Note (required if damaged)", widget=forms.Textarea(attrs={"rows": 2})
    )

    def clean(self):
        data = super().clean()
        if data.get("condition") == BorrowRequest.DAMAGED and not data.get("note", "").strip():
            self.add_error("note", "Please describe the damage.")
        return data


class DummyPaymentForm(BootstrapFormMixin, forms.Form):
    """Looks like a card form but NOTHING is stored or charged (demo only)."""

    METHODS = [("card", "Credit / debit card"), ("upi", "UPI"), ("netbanking", "Net banking")]
    method = forms.ChoiceField(choices=METHODS, initial="card", label="Payment method")
    name_on_card = forms.CharField(max_length=60, required=False, label="Name on card / UPI ID")
    card_number = forms.CharField(
        max_length=19, required=False, label="Card number", widget=forms.TextInput(attrs={"placeholder": "4111 1111 1111 1111"})
    )
    expiry = forms.CharField(max_length=5, required=False, widget=forms.TextInput(attrs={"placeholder": "MM/YY"}))
    cvv = forms.CharField(max_length=4, required=False, label="CVV", widget=forms.PasswordInput(attrs={"placeholder": "123"}))

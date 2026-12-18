from django import forms
from django.contrib.auth import get_user_model
from django.contrib.auth.forms import AuthenticationForm, PasswordChangeForm, PasswordResetForm, SetPasswordForm, UserCreationForm

from core.forms import BootstrapFormMixin

from .models import Profile

User = get_user_model()


class RegisterForm(BootstrapFormMixin, UserCreationForm):
    first_name = forms.CharField(max_length=60, label="First name")
    last_name = forms.CharField(max_length=60, label="Last name", required=False)
    email = forms.EmailField(label="Email")
    phone = forms.CharField(max_length=15, required=False, label="Phone")

    class Meta:
        model = User
        fields = ("username", "first_name", "last_name", "email", "phone", "password1", "password2")

    def clean_email(self):
        email = self.cleaned_data["email"].lower()
        if User.objects.filter(email__iexact=email).exists():
            raise forms.ValidationError("An account with this email already exists.")
        return email

    def save(self, commit=True):
        user = super().save(commit=False)
        user.email = self.cleaned_data["email"]
        user.first_name = self.cleaned_data["first_name"]
        user.last_name = self.cleaned_data["last_name"]
        if commit:
            user.save()
            profile = user.profile
            profile.phone = self.cleaned_data.get("phone", "")
            profile.save()
        return user


class LoginForm(BootstrapFormMixin, AuthenticationForm):
    pass


class UserUpdateForm(BootstrapFormMixin, forms.ModelForm):
    class Meta:
        model = User
        fields = ("first_name", "last_name", "email")

    def clean_email(self):
        email = self.cleaned_data["email"].lower()
        if User.objects.filter(email__iexact=email).exclude(pk=self.instance.pk).exists():
            raise forms.ValidationError("This email is used by another account.")
        return email


class ProfileUpdateForm(BootstrapFormMixin, forms.ModelForm):
    class Meta:
        model = Profile
        fields = ("phone", "address", "bio", "avatar")
        widgets = {"bio": forms.Textarea(attrs={"rows": 3})}


class ShareNestPasswordChangeForm(BootstrapFormMixin, PasswordChangeForm):
    pass


class ShareNestPasswordResetForm(BootstrapFormMixin, PasswordResetForm):
    pass


class ShareNestSetPasswordForm(BootstrapFormMixin, SetPasswordForm):
    pass

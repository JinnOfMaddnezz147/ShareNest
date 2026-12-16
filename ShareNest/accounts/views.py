from django.contrib import messages
from django.contrib.auth import get_user_model, login
from django.contrib.auth.decorators import login_required
from django.contrib.auth.views import LoginView
from django.shortcuts import get_object_or_404, redirect, render

from bookings.models import BorrowRequest
from items.models import Item

from .forms import LoginForm, ProfileUpdateForm, RegisterForm, UserUpdateForm

User = get_user_model()


def register(request):
    if request.user.is_authenticated:
        return redirect("core:home")
    form = RegisterForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        user = form.save()
        login(request, user)
        messages.success(request, f"Welcome to ShareNest, {user.first_name}! Join a community to start sharing.")
        return redirect("communities:list")
    return render(request, "accounts/register.html", {"form": form})


class ShareNestLoginView(LoginView):
    template_name = "accounts/login.html"
    authentication_form = LoginForm
    redirect_authenticated_user = True


@login_required
def profile(request):
    user = request.user
    my_items = Item.objects.filter(owner=user).count()
    lent = BorrowRequest.objects.filter(item__owner=user, status="completed").count()
    borrowed = BorrowRequest.objects.filter(borrower=user, status="completed").count()
    reviews = user.reviews_received.select_related("reviewer", "request__item")[:5]
    return render(
        request,
        "accounts/profile.html",
        {
            "profile_user": user,
            "my_items": my_items,
            "lent": lent,
            "borrowed": borrowed,
            "reviews": reviews,
            "rating": user.profile.rating_summary(),
            "memberships": user.memberships.filter(status="approved").select_related("community"),
        },
    )


@login_required
def profile_edit(request):
    user_form = UserUpdateForm(request.POST or None, instance=request.user)
    profile_form = ProfileUpdateForm(request.POST or None, request.FILES or None, instance=request.user.profile)
    if request.method == "POST" and user_form.is_valid() and profile_form.is_valid():
        user_form.save()
        profile_form.save()
        messages.success(request, "Your profile has been updated.")
        return redirect("accounts:profile")
    return render(request, "accounts/profile_edit.html", {"user_form": user_form, "profile_form": profile_form})


@login_required
def public_profile(request, user_id):
    owner = get_object_or_404(User, pk=user_id, is_active=True)
    if owner == request.user:
        return redirect("accounts:profile")
    from items.utils import visible_items

    items = visible_items(request.user).filter(owner=owner)
    reviews = owner.reviews_received.select_related("reviewer", "request__item")
    return render(
        request,
        "accounts/public_profile.html",
        {
            "owner": owner,
            "items": items,
            "reviews": reviews,
            "rating": owner.profile.rating_summary(),
        },
    )

from django.contrib.auth import get_user_model
from django.shortcuts import render

from bookings.models import BorrowRequest
from communities.models import Community
from items.models import Item
from items.utils import visible_items


def home(request):
    User = get_user_model()
    stats = {
        "members": User.objects.filter(is_active=True, is_staff=False).count(),
        "communities": Community.objects.filter(is_active=True).count(),
        "items": Item.objects.filter(is_hidden=False).count(),
        "shared": BorrowRequest.objects.filter(status="completed").count(),
    }
    recent_items = []
    my_communities = []
    if request.user.is_authenticated:
        recent_items = visible_items(request.user).select_related("category", "owner")[:6]
        my_communities = Community.objects.filter(
            memberships__user=request.user, memberships__status="approved", is_active=True
        )
    featured_communities = Community.objects.filter(is_active=True)[:3]
    return render(
        request,
        "home.html",
        {
            "stats": stats,
            "recent_items": recent_items,
            "my_communities": my_communities,
            "featured_communities": featured_communities,
        },
    )


def about(request):
    return render(request, "about.html")

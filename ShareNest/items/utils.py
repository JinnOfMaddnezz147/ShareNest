from django.db.models import Q

from .models import Item


def visible_items(user):
    """Items a user is allowed to see: own items + items shared in communities
    where the user is an approved member. Admins see everything not hidden."""
    qs = Item.objects.filter(is_hidden=False, owner__is_active=True)
    if user.is_staff:
        return qs
    return qs.filter(
        Q(owner=user)
        | Q(
            communities__memberships__user=user,
            communities__memberships__status="approved",
            communities__is_active=True,
        )
    ).distinct()

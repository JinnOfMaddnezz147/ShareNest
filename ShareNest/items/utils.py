from django.db.models import Exists, OuterRef, Q

from communities.models import Membership

from .models import Item


def visible_items(user):
    """Items a user is allowed to browse.

    A member sees their own items plus items shared in an active community
    where *both* the viewer and the item's owner are approved members - so when
    a manager removes (or an owner leaves) a community, that owner's items stop
    appearing there. Administrators see every item that is not hidden.
    """
    qs = Item.objects.filter(is_hidden=False, owner__is_active=True)
    if user.is_staff:
        return qs
    owner_is_member = Membership.objects.filter(
        community_id=OuterRef("community_id"), user_id=OuterRef("item__owner_id"), status="approved"
    )
    shared_ids = (
        Item.communities.through.objects.filter(
            community__is_active=True,
            community__memberships__user=user,
            community__memberships__status="approved",
        )
        .filter(Exists(owner_is_member))
        .values("item_id")
    )
    return qs.filter(Q(owner=user) | Q(pk__in=shared_ids)).distinct()


def can_view_item(user, item):
    """Single-item check. Administrators may open any item (hidden ones,
    items of deactivated owners) so links from the admin panel never 404."""
    if user.is_staff or item.owner_id == user.id:
        return True
    return visible_items(user).filter(pk=item.pk).exists()

from .models import Community


def user_communities(user):
    """Active communities in which the user is an approved member."""
    return Community.objects.filter(
        memberships__user=user, memberships__status="approved", is_active=True
    ).distinct()

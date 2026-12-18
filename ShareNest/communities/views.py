from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.db.models import Count, Q
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST

from items.models import Item

from .models import Community, Membership


@login_required
def community_list(request):
    q = request.GET.get("q", "").strip()
    communities = Community.objects.filter(is_active=True).annotate(
        members=Count("memberships", filter=Q(memberships__status="approved"), distinct=True),
        item_total=Count("items", filter=Q(items__is_hidden=False), distinct=True),
    )
    if q:
        communities = communities.filter(Q(name__icontains=q) | Q(location__icontains=q) | Q(description__icontains=q))
    my_status = {m.community_id: m.status for m in request.user.memberships.all()}
    for c in communities:
        c.my_status = my_status.get(c.id)
    return render(request, "communities/list.html", {"communities": communities, "q": q})


@login_required
def community_detail(request, pk):
    # Administrators may open inactive communities (links from the admin panel).
    communities = Community.objects.all() if request.user.is_staff else Community.objects.filter(is_active=True)
    community = get_object_or_404(communities, pk=pk)
    membership = Membership.objects.filter(user=request.user, community=community).first()
    is_member = membership is not None and membership.status == "approved"
    is_manager = community.manager_id == request.user.id
    can_view = is_member or is_manager or request.user.is_staff
    items = []
    members = []
    if can_view:
        # Only items whose owner is still an approved member of this community.
        items = (
            Item.objects.filter(
                communities=community,
                is_hidden=False,
                owner__memberships__community=community,
                owner__memberships__status="approved",
            )
            .select_related("category", "owner")
            .distinct()
            .order_by("-created_at")
        )
        members = community.memberships.filter(status="approved").select_related("user")
    return render(
        request,
        "communities/detail.html",
        {
            "community": community,
            "membership": membership,
            "is_member": is_member,
            "is_manager": is_manager,
            "can_view": can_view,
            "items": items,
            "members": members,
        },
    )


@login_required
@require_POST
def join(request, pk):
    community = get_object_or_404(Community, pk=pk, is_active=True)
    membership, created = Membership.objects.get_or_create(user=request.user, community=community)
    if created:
        messages.success(request, f"Join request sent to the manager of {community.name}.")
    elif membership.status in ("rejected", "removed"):
        membership.status = "pending"
        membership.decided_at = None
        membership.save()
        messages.success(request, f"Join request re-sent to {community.name}.")
    elif membership.status == "pending":
        messages.info(request, "Your request is still waiting for the manager's approval.")
    else:
        messages.info(request, "You are already a member of this community.")
    return redirect("communities:detail", pk=pk)


@login_required
@require_POST
def leave(request, pk):
    community = get_object_or_404(Community, pk=pk)
    membership = get_object_or_404(Membership, user=request.user, community=community)
    if community.manager_id == request.user.id:
        messages.error(request, "You are the manager of this community and cannot leave it.")
    else:
        membership.set_status("removed")
        messages.success(request, f"You left {community.name}.")
    return redirect("communities:my")


@login_required
def my_communities(request):
    memberships = request.user.memberships.select_related("community", "community__manager").all()
    return render(request, "communities/my.html", {"memberships": memberships})

from django.contrib import admin

from .models import Community, Membership


@admin.register(Community)
class CommunityAdmin(admin.ModelAdmin):
    list_display = ("name", "location", "manager", "is_active")
    list_filter = ("is_active",)
    search_fields = ("name", "location")


@admin.register(Membership)
class MembershipAdmin(admin.ModelAdmin):
    list_display = ("user", "community", "status", "requested_at")
    list_filter = ("status", "community")

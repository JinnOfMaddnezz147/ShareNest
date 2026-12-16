from django.contrib import admin

from .models import Complaint, Review


@admin.register(Review)
class ReviewAdmin(admin.ModelAdmin):
    list_display = ("reviewer", "reviewee", "rating", "created_at")


@admin.register(Complaint)
class ComplaintAdmin(admin.ModelAdmin):
    list_display = ("id", "subject", "complainant", "against_user", "status", "created_at")
    list_filter = ("status", "category")

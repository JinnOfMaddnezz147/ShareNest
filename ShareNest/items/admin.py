from django.contrib import admin

from .models import Category, Item


@admin.register(Category)
class CategoryAdmin(admin.ModelAdmin):
    list_display = ("name", "icon")


@admin.register(Item)
class ItemAdmin(admin.ModelAdmin):
    list_display = ("title", "owner", "category", "borrow_fee", "security_deposit", "is_available", "is_hidden")
    list_filter = ("category", "is_available", "is_hidden")
    search_fields = ("title", "owner__username")

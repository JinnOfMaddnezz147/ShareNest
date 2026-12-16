from django.contrib import admin

from .models import BorrowRequest, Transaction


@admin.register(BorrowRequest)
class BorrowRequestAdmin(admin.ModelAdmin):
    list_display = ("id", "item", "borrower", "start_date", "end_date", "status", "fee_total", "deposit_amount")
    list_filter = ("status",)


@admin.register(Transaction)
class TransactionAdmin(admin.ModelAdmin):
    list_display = ("reference", "kind", "amount", "user", "request", "created_at")
    list_filter = ("kind",)

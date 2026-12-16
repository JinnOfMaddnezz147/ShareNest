from django.urls import path

from . import views

app_name = "bookings"

urlpatterns = [
    path("item/<int:item_id>/request/", views.request_item, name="request_item"),
    path("mine/", views.my_requests, name="mine"),
    path("incoming/", views.incoming, name="incoming"),
    path("history/", views.history, name="history"),
    path("transactions/", views.my_transactions, name="transactions"),
    path("<int:pk>/", views.detail, name="detail"),
    path("<int:pk>/cancel/", views.cancel, name="cancel"),
    path("<int:pk>/pay/", views.pay, name="pay"),
    path("<int:pk>/returned/", views.mark_returned, name="mark_returned"),
    path("<int:pk>/handover/", views.hand_over, name="hand_over"),
    path("<int:pk>/confirm-return/", views.confirm_return, name="confirm_return"),
    path("<int:pk>/decide/<str:decision>/", views.decide, name="decide"),
]

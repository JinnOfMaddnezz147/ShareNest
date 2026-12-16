from django.urls import path

from . import views

app_name = "items"

urlpatterns = [
    path("", views.browse, name="browse"),
    path("mine/", views.my_items, name="mine"),
    path("add/", views.item_add, name="add"),
    path("<int:pk>/", views.item_detail, name="detail"),
    path("<int:pk>/edit/", views.item_edit, name="edit"),
    path("<int:pk>/delete/", views.item_delete, name="delete"),
    path("<int:pk>/toggle/", views.item_toggle, name="toggle"),
]

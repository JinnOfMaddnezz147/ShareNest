from django.urls import path

from . import views

app_name = "dashboard"

urlpatterns = [
    # Community manager
    path("manager/", views.manager_home, name="manager_home"),
    path("manager/community/<int:pk>/", views.manager_community, name="manager_community"),
    path("manager/community/<int:pk>/item/<int:item_id>/unlink/", views.manager_item_unlink, name="manager_item_unlink"),
    path("manager/membership/<int:pk>/<str:action>/", views.membership_action, name="membership_action"),
    # Administrator
    path("admin-panel/", views.admin_home, name="admin_home"),
    path("admin-panel/users/", views.admin_users, name="admin_users"),
    path("admin-panel/users/<int:pk>/toggle/", views.admin_user_toggle, name="admin_user_toggle"),
    path("admin-panel/communities/", views.admin_communities, name="admin_communities"),
    path("admin-panel/communities/new/", views.admin_community_form, name="admin_community_new"),
    path("admin-panel/communities/<int:pk>/edit/", views.admin_community_form, name="admin_community_edit"),
    path("admin-panel/items/", views.admin_items, name="admin_items"),
    path("admin-panel/items/<int:pk>/toggle/", views.admin_item_toggle, name="admin_item_toggle"),
    path("admin-panel/bookings/", views.admin_bookings, name="admin_bookings"),
    path("admin-panel/transactions/", views.admin_transactions, name="admin_transactions"),
    path("admin-panel/complaints/", views.admin_complaints, name="admin_complaints"),
    path("admin-panel/complaints/<int:pk>/", views.admin_complaint_detail, name="admin_complaint_detail"),
    path("admin-panel/categories/", views.admin_categories, name="admin_categories"),
    path("admin-panel/categories/<int:pk>/edit/", views.admin_category_edit, name="admin_category_edit"),
    path("admin-panel/categories/<int:pk>/delete/", views.admin_category_delete, name="admin_category_delete"),
]

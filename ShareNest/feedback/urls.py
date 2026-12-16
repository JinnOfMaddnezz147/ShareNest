from django.urls import path

from . import views

app_name = "feedback"

urlpatterns = [
    path("review/<int:request_id>/", views.review_create, name="review"),
    path("complaints/new/", views.complaint_create, name="complaint_new"),
    path("complaints/", views.my_complaints, name="my_complaints"),
    path("complaints/<int:pk>/", views.complaint_detail, name="complaint_detail"),
]

"""URLs for driver module."""

from django.urls import path
from . import driver_views

app_name = "driver"

urlpatterns = [
    # Driver registration and profile
    path("register/", driver_views.driver_registration, name="registration"),
    path("dashboard/", driver_views.driver_dashboard, name="dashboard"),
    path("profile/", driver_views.driver_profile, name="profile"),

    # Vehicle management
    path("vehicles/", driver_views.vehicle_list, name="vehicle_list"),
    path("vehicles/add/", driver_views.vehicle_create, name="vehicle_create"),
    path("vehicles/<int:vehicle_id>/edit/", driver_views.vehicle_update, name="vehicle_update"),
    path("vehicles/<int:vehicle_id>/delete/", driver_views.vehicle_delete, name="vehicle_delete"),

    # Transport jobs
    path("jobs/", driver_views.available_jobs, name="available_jobs"),
    path("jobs/<int:job_id>/", driver_views.job_detail, name="job_detail"),
    path("jobs/<int:job_id>/accept/", driver_views.accept_job, name="accept_job"),
    path("jobs/<int:job_id>/reject/", driver_views.reject_job, name="reject_job"),

    # Delivery tracking
    path("active-deliveries/", driver_views.active_deliveries, name="active_deliveries"),
    path("completed-deliveries/", driver_views.completed_deliveries, name="completed_deliveries"),
    path("delivery/<int:job_id>/", driver_views.delivery_tracking, name="delivery_tracking"),

    # Earnings
    path("earnings/", driver_views.earnings_dashboard, name="earnings"),

    # Reviews
    path("reviews/", driver_views.driver_reviews, name="reviews"),
    path("jobs/<int:job_id>/review/", driver_views.submit_review, name="submit_review"),

    # Public profile
    path("<int:driver_id>/profile/", driver_views.driver_public_profile, name="public_profile"),
]
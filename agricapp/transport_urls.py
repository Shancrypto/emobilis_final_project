"""URLs for transport module."""

from django.urls import path
from . import driver_views

app_name = "transport"

urlpatterns = [
    path("request/", driver_views.request_transport, name="request"),
    path("my-requests/", driver_views.my_transport_requests, name="my_requests"),
    path("find-driver/", driver_views.find_driver, name="find_driver"),
]
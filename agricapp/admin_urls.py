"""URL configuration for the custom Smart Agric admin panel (/admin-dashboard/)."""
from django.urls import path

from . import admin_views

app_name = "adminpanel"

urlpatterns = [
    path("login/", admin_views.admin_login, name="login"),
    path("forgot-password/", admin_views.admin_forgot_password, name="forgot"),
    path("logout/", admin_views.admin_logout, name="logout"),
    path("dashboard/", admin_views.dashboard, name="dashboard"),

    path("users/", admin_views.users, name="users"),
    path("users/<int:pk>/", admin_views.user_detail, name="user_detail"),
    path("users/<int:pk>/toggle-active/", admin_views.user_toggle_active, name="user_toggle_active"),
    path("users/<int:pk>/verify/", admin_views.user_verify, name="user_verify"),

    path("farmers/", admin_views.farmers, name="farmers"),
    path("buyers/", admin_views.buyers, name="buyers"),
    path("drivers/", admin_views.drivers, name="drivers"),
    path("drivers/<int:pk>/verify/", admin_views.driver_verify, name="driver_verify"),
    path("vehicles/<int:pk>/toggle/", admin_views.vehicle_toggle_availability, name="vehicle_toggle"),

    path("products/", admin_views.products, name="products"),
    path("products/<int:pk>/edit/", admin_views.product_edit, name="product_edit"),
    path("products/<int:pk>/toggle-approval/", admin_views.product_toggle_approval, name="product_toggle_approval"),
    path("products/<int:pk>/set-status/", admin_views.product_set_status, name="product_set_status"),

    path("orders/", admin_views.orders, name="orders"),
    path("orders/<int:pk>/approve/", admin_views.order_approve, name="order_approve"),
    path("orders/<int:pk>/reject/", admin_views.order_reject, name="order_reject"),

    path("payments/", admin_views.payments, name="payments"),
    path("deliveries/", admin_views.deliveries, name="deliveries"),
    path("analytics/", admin_views.analytics, name="analytics"),
    path("messages/", admin_views.message_list, name="messages"),
    path("notifications/", admin_views.notifications, name="notifications"),
    path("notifications/<int:pk>/read/", admin_views.notification_read, name="notification_read"),
    path("image-library/", admin_views.image_library, name="image_library"),
    path("image-library/add/", admin_views.image_library_add, name="image_library_add"),
    path("image-library/<int:pk>/edit/", admin_views.image_library_edit, name="image_library_edit"),
    path("image-library/<int:pk>/toggle/", admin_views.image_library_toggle, name="image_library_toggle"),
    path("image-library/<int:pk>/delete/", admin_views.image_library_delete, name="image_library_delete"),

    path("settings/", admin_views.settings_page, name="settings"),
]

"""Custom Smart Agric administration panel (server-rendered).

Mounted at ``/admin-dashboard/``. Completely separate from both the Django
admin (``/admin/``) and the in-app SPA admin views — it reuses the same models,
permissions rules and payment service functions, but renders its own
professional dashboard UI.

Access rule: authenticated users with ``role == "admin"`` OR ``is_staff`` OR
``is_superuser``. Everyone else is bounced back to the admin login page.
"""
from __future__ import annotations

import logging
from datetime import timedelta
from decimal import Decimal

from django.contrib import messages
from django.contrib.auth import authenticate, login, logout
from django.contrib.auth.decorators import login_required
from django.core.paginator import Paginator
from django.db.models import Count, Q, Sum
from django.db.models.functions import TruncMonth
from django.http import HttpResponseForbidden
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.http import require_POST

from .models import (
    DriverProfile,
    Message,
    Order,
    Payment,
    PaymentNotification,
    Product,
    ProductImage,
    TransportRequest,
    User,
    Vehicle,
)
from .services import mpesa
from .services.payments import PaymentError, approve_paid_order, reject_paid_order

logger = logging.getLogger(__name__)

PAGE_SIZE = 20


# ---------------------------------------------------------------------------
# Access control
# ---------------------------------------------------------------------------
def is_admin_user(user) -> bool:
    return bool(
        user
        and user.is_authenticated
        and (user.role == User.Role.ADMIN or user.is_staff or user.is_superuser)
    )


def admin_required(view_func):
    """Redirect anonymous/non-admin users to the admin login page."""
    from functools import wraps

    @wraps(view_func)
    def wrapper(request, *args, **kwargs):
        if not request.user.is_authenticated:
            return redirect("adminpanel:login")
        if not is_admin_user(request.user):
            messages.error(request, "Administrator access only.")
            return redirect("adminpanel:login")
        return view_func(request, *args, **kwargs)

    return wrapper


def admin_context(request) -> dict:
    """Sidebar badge counts + unread admin notifications for every panel page."""
    pending_orders = Order.objects.filter(
        payment_status=Order.PaymentStatus.PAID,
        approval_status=Order.ApprovalStatus.PENDING,
    ).count()
    pending_farmers = User.objects.filter(
        role=User.Role.FARMER,
        verification_status=User.VerificationStatus.PENDING,
    ).count()
    pending_drivers = DriverProfile.objects.filter(
        verification_status=DriverProfile.VerificationStatus.PENDING
    ).count()
    unread_notifs = PaymentNotification.objects.filter(
        recipient=request.user, is_read=False
    ).count()
    return {
        "nav_counts": {
            "orders": pending_orders,
            "farmers": pending_farmers,
            "drivers": pending_drivers,
            "notifications": unread_notifs,
        },
        "today": timezone.localtime().strftime("%A, %d %B %Y"),
    }


def render_admin(request, template, context=None, **kwargs):
    ctx = admin_context(request)
    ctx.update(context or {})
    return render(request, f"admin_panel/{template}", ctx, **kwargs)


def paginate(queryset, request, per_page=PAGE_SIZE):
    page = Paginator(queryset, per_page).get_page(request.GET.get("page"))
    return page


# ---------------------------------------------------------------------------
# Auth
# ---------------------------------------------------------------------------
def admin_login(request):
    if request.user.is_authenticated and is_admin_user(request.user):
        return redirect("adminpanel:dashboard")
    if request.method == "POST":
        username = (request.POST.get("username") or "").strip()
        password = request.POST.get("password") or ""
        remember = bool(request.POST.get("remember"))
        user = authenticate(request, username=username, password=password)
        if user is not None and is_admin_user(user):
            login(request, user)
            if not remember:
                request.session.set_expiry(0)  # browser-session only
            messages.success(request, "Welcome to Smart Agric Administration!")
            return redirect("adminpanel:dashboard")
        messages.error(request, "Invalid administrator credentials. Please try again.")
    return render(request, "admin_panel/login.html", {"today": timezone.localtime().strftime("%d %B %Y")})


def admin_forgot_password(request):
    """Password reset via the existing email-code API (/api/auth/password-reset*/)."""
    return render(request, "admin_panel/forgot.html")


@require_POST
def admin_logout(request):
    logout(request)
    messages.success(request, "You have been logged out of the admin panel.")
    return redirect("adminpanel:login")


# ---------------------------------------------------------------------------
# Dashboard
# ---------------------------------------------------------------------------
@admin_required
def dashboard(request):
    users = User.objects
    orders = Order.objects
    payments = Payment.objects
    drivers = DriverProfile.objects
    products = Product.objects

    paid_payments = payments.filter(status=Payment.Status.SUCCESS)
    stats = {
        "total_users": users.count(),
        "buyers": users.filter(role=User.Role.BUYER).count(),
        "farmers": users.filter(role=User.Role.FARMER).count(),
        "drivers": users.filter(role=User.Role.DRIVER).count(),
        "admins": users.filter(Q(role=User.Role.ADMIN) | Q(is_staff=True) | Q(is_superuser=True)).count(),
        "total_products": products.count(),
        "active_products": products.filter(status=Product.Status.ACTIVE, is_approved=True).count(),
        "total_orders": orders.count(),
        "paid_orders": orders.filter(payment_status=Order.PaymentStatus.PAID).count(),
        "pending_approvals": orders.filter(
            payment_status=Order.PaymentStatus.PAID,
            approval_status=Order.ApprovalStatus.PENDING,
        ).count(),
        "total_revenue": paid_payments.aggregate(t=Sum("amount"))["t"] or Decimal("0"),
        "delivered": orders.filter(status__in=[Order.Status.DELIVERED]).count(),
        "pending_driver_verifications": drivers.filter(
            verification_status=DriverProfile.VerificationStatus.PENDING
        ).count(),
        "pending_farmer_verifications": users.filter(
            role=User.Role.FARMER,
            verification_status=User.VerificationStatus.PENDING,
        ).count(),
    }

    recent_orders = orders.select_related("buyer", "product", "product__farmer").order_by("-created_at")[:8]
    recent_payments = payments.select_related("buyer", "order").order_by("-created_at")[:8]

    return render_admin(request, "dashboard.html", {
        "stats": stats,
        "recent_orders": recent_orders,
        "recent_payments": recent_payments,
    })


# ---------------------------------------------------------------------------
# Users
# ---------------------------------------------------------------------------
@admin_required
def users(request):
    qs = User.objects.all().order_by("-date_joined")
    search = (request.GET.get("q") or "").strip()
    role = (request.GET.get("role") or "").strip()
    status_filter = (request.GET.get("status") or "").strip()
    if search:
        qs = qs.filter(Q(username__icontains=search) | Q(email__icontains=search) | Q(phone__icontains=search))
    if role:
        qs = qs.filter(role=role)
    if status_filter == "active":
        qs = qs.filter(is_active=True)
    elif status_filter == "inactive":
        qs = qs.filter(is_active=False)
    return render_admin(request, "users.html", {
        "page_obj": paginate(qs, request),
        "search": search, "role": role, "status": status_filter,
    })


@admin_required
def user_detail(request, pk):
    user = get_object_or_404(User.objects.select_related("farmer_profile", "buyer_profile", "driver_profile"), pk=pk)
    return render_admin(request, "user_detail.html", {
        "target": user,
        "farmer_profile": getattr(user, "farmer_profile", None),
        "buyer_profile": getattr(user, "buyer_profile", None),
        "driver_profile": getattr(user, "driver_profile", None),
        "products": user.products.select_related("farmer").order_by("-created_at")[:20] if user.role == User.Role.FARMER else [],
        "orders_placed": user.orders_placed.select_related("product").order_by("-created_at")[:20],
    })


@admin_required
@require_POST
def user_toggle_active(request, pk):
    target = get_object_or_404(User, pk=pk)
    if target.pk == request.user.pk:
        messages.error(request, "You cannot deactivate your own account.")
    else:
        target.is_active = not target.is_active
        target.save(update_fields=["is_active"])
        messages.success(request, f"{target.username} is now {'active' if target.is_active else 'deactivated'}.")
    return redirect("adminpanel:user_detail", pk=pk)


@admin_required
@require_POST
def user_verify(request, pk):
    """Approve/reject verification for farmer or driver accounts."""
    target = get_object_or_404(User, pk=pk)
    decision = (request.POST.get("decision") or "").strip()
    reason = (request.POST.get("reason") or "").strip()
    if decision not in {"approved", "rejected"}:
        messages.error(request, "Decision must be approved or rejected.")
        return redirect("adminpanel:user_detail", pk=pk)
    if target.role not in {User.Role.FARMER, User.Role.DRIVER}:
        messages.error(request, "Only farmer and driver accounts require verification.")
        return redirect("adminpanel:user_detail", pk=pk)

    target.is_verified = decision == "approved"
    target.verification_status = decision
    target.verified_by = request.user
    target.verified_at = timezone.now() if target.is_verified else None
    target.verification_rejection_reason = reason
    target.save(update_fields=[
        "is_verified", "verification_status", "verified_by", "verified_at",
        "verification_rejection_reason",
    ])

    if target.role == User.Role.DRIVER and hasattr(target, "driver_profile"):
        profile = target.driver_profile
        profile.verification_status = (
            DriverProfile.VerificationStatus.VERIFIED
            if target.is_verified else DriverProfile.VerificationStatus.REJECTED
        )
        profile.verified_by = request.user
        profile.verified_at = target.verified_at
        profile.rejection_reason = reason
        profile.save(update_fields=[
            "verification_status", "verified_by", "verified_at", "rejection_reason", "updated_at",
        ])
    messages.success(request, f"{target.username} verification {decision}.")
    return redirect("adminpanel:user_detail", pk=pk)


# ---------------------------------------------------------------------------
# Farmers / Buyers / Drivers directories
# ---------------------------------------------------------------------------
def _role_directory(request, role):
    qs = User.objects.filter(role=role).order_by("-date_joined")
    search = (request.GET.get("q") or "").strip()
    vstatus = (request.GET.get("vstatus") or "").strip()
    if search:
        qs = qs.filter(Q(username__icontains=search) | Q(email__icontains=search) | Q(phone__icontains=search))
    if vstatus:
        qs = qs.filter(verification_status=vstatus)
    return qs, search, vstatus


@admin_required
def farmers(request):
    qs, search, vstatus = _role_directory(request, User.Role.FARMER)
    return render_admin(request, "farmers.html", {
        "page_obj": paginate(qs.select_related("farmer_profile"), request),
        "search": search, "vstatus": vstatus,
    })


@admin_required
def buyers(request):
    qs, search, vstatus = _role_directory(request, User.Role.BUYER)
    return render_admin(request, "buyers.html", {
        "page_obj": paginate(qs.select_related("buyer_profile"), request),
        "search": search, "vstatus": vstatus,
    })


@admin_required
def drivers(request):
    qs = DriverProfile.objects.select_related("user").prefetch_related("vehicles").order_by("-created_at")
    search = (request.GET.get("q") or "").strip()
    vstatus = (request.GET.get("vstatus") or "").strip()
    if search:
        qs = qs.filter(
            Q(user__username__icontains=search) | Q(user__email__icontains=search)
            | Q(county__icontains=search) | Q(town__icontains=search)
            | Q(driving_license_number__icontains=search)
        )
    if vstatus:
        qs = qs.filter(verification_status=vstatus)
    return render_admin(request, "drivers.html", {
        "page_obj": paginate(qs, request),
        "search": search, "vstatus": vstatus,
    })


@admin_required
@require_POST
def driver_verify(request, pk):
    driver = get_object_or_404(DriverProfile.objects.select_related("user"), pk=pk)
    decision = (request.POST.get("decision") or "").strip()
    reason = (request.POST.get("reason") or "").strip()
    mapping = {
        "verified": DriverProfile.VerificationStatus.VERIFIED,
        "rejected": DriverProfile.VerificationStatus.REJECTED,
        "suspended": DriverProfile.VerificationStatus.SUSPENDED,
        "pending": DriverProfile.VerificationStatus.PENDING,
    }
    if decision not in mapping:
        messages.error(request, "Invalid decision.")
        return redirect("adminpanel:drivers")
    driver.verification_status = mapping[decision]
    driver.verified_by = request.user
    driver.verified_at = timezone.now() if decision == "verified" else None
    driver.rejection_reason = reason
    driver.save(update_fields=[
        "verification_status", "verified_by", "verified_at", "rejection_reason", "updated_at",
    ])
    user = driver.user
    user.is_verified = decision == "verified"
    user.verification_status = "approved" if decision == "verified" else (
        "rejected" if decision == "rejected" else "pending"
    )
    user.verified_by = request.user
    user.verified_at = driver.verified_at
    user.verification_rejection_reason = reason
    user.save(update_fields=[
        "is_verified", "verification_status", "verified_by", "verified_at",
        "verification_rejection_reason",
    ])
    messages.success(request, f"Driver {user.username} marked {decision}.")
    return redirect("adminpanel:drivers")


@admin_required
@require_POST
def vehicle_toggle_availability(request, pk):
    vehicle = get_object_or_404(Vehicle.objects.select_related("driver__user"), pk=pk)
    vehicle.availability_status = (
        Vehicle.AvailabilityStatus.UNAVAILABLE
        if vehicle.availability_status == Vehicle.AvailabilityStatus.AVAILABLE
        else Vehicle.AvailabilityStatus.AVAILABLE
    )
    vehicle.save(update_fields=["availability_status", "updated_at"])
    messages.success(request, f"Vehicle {vehicle.registration_number} is now {vehicle.get_availability_status_display()}.")
    return redirect("adminpanel:drivers")


# ---------------------------------------------------------------------------
# Products
# ---------------------------------------------------------------------------
@admin_required
def products(request):
    qs = Product.objects.select_related("farmer").order_by("-created_at")
    search = (request.GET.get("q") or "").strip()
    category = (request.GET.get("category") or "").strip()
    status_filter = (request.GET.get("status") or "").strip()
    if search:
        qs = qs.filter(Q(name__icontains=search) | Q(farmer__username__icontains=search) | Q(category__icontains=search))
    if category:
        qs = qs.filter(category__iexact=category)
    if status_filter:
        qs = qs.filter(status=status_filter)
    categories = Product.objects.exclude(category="").values_list("category", flat=True).distinct()
    return render_admin(request, "products.html", {
        "page_obj": paginate(qs, request),
        "search": search, "category": category, "status": status_filter,
        "categories": sorted(categories),
    })


@admin_required
def product_edit(request, pk):
    product = get_object_or_404(Product.objects.select_related("farmer"), pk=pk)
    if request.method == "POST":
        product.name = (request.POST.get("name") or product.name).strip()
        product.category = (request.POST.get("category") or "").strip()
        product.description = (request.POST.get("description") or "").strip()
        product.location = (request.POST.get("location") or "").strip()
        product.price_per_kg = request.POST.get("price_per_kg") or product.price_per_kg
        product.quantity_kg = request.POST.get("quantity_kg") or product.quantity_kg
        product.status = request.POST.get("status") or product.status
        product.is_approved = bool(request.POST.get("is_approved"))
        product.save()
        messages.success(request, f"Product '{product.name}' updated.")
        return redirect("adminpanel:products")
    return render_admin(request, "product_edit.html", {"product": product})


@admin_required
@require_POST
def product_toggle_approval(request, pk):
    product = get_object_or_404(Product, pk=pk)
    product.is_approved = not product.is_approved
    product.save(update_fields=["is_approved", "updated_at"])
    messages.success(request, f"'{product.name}' is now {'approved' if product.is_approved else 'unapproved'}.")
    return redirect("adminpanel:products")


@admin_required
@require_POST
def product_set_status(request, pk):
    """Soft-remove / restore — never deletes the row so order history survives."""
    product = get_object_or_404(Product, pk=pk)
    new_status = (request.POST.get("status") or "").strip()
    allowed = {c for c, _ in Product.Status.choices}
    if new_status not in allowed:
        messages.error(request, "Invalid status.")
    else:
        product.status = new_status
        product.save(update_fields=["status", "updated_at"])
        messages.success(request, f"'{product.name}' status set to {product.get_status_display()}.")
    return redirect("adminpanel:products")


# ---------------------------------------------------------------------------
# Orders
# ---------------------------------------------------------------------------
@admin_required
def orders(request):
    qs = Order.objects.select_related("buyer", "product", "product__farmer").order_by("-created_at")
    for param in ("status", "payment_status", "approval_status"):
        val = (request.GET.get(param) or "").strip()
        if val:
            qs = qs.filter(**{param: val})
    search = (request.GET.get("q") or "").strip()
    if search:
        qs = qs.filter(
            Q(buyer__username__icontains=search)
            | Q(product__name__icontains=search)
            | Q(product__farmer__username__icontains=search)
        )
    return render_admin(request, "orders.html", {
        "page_obj": paginate(qs, request),
        "search": search,
        "filters": {k: request.GET.get(k, "") for k in ("status", "payment_status", "approval_status")},
    })


@admin_required
@require_POST
def order_approve(request, pk):
    order = get_object_or_404(Order.objects.select_related("buyer", "product"), pk=pk)
    note = (request.POST.get("note") or "").strip()
    try:
        approve_paid_order(order, request.user, note=note)
        messages.success(request, f"Order #ORD-{order.pk} approved and the seller notified.")
    except PaymentError as exc:
        messages.error(request, str(exc))
    return redirect("adminpanel:orders")


@admin_required
@require_POST
def order_reject(request, pk):
    order = get_object_or_404(Order.objects.select_related("buyer", "product"), pk=pk)
    reason = (request.POST.get("reason") or "").strip()
    try:
        reject_paid_order(order, request.user, reason=reason)
        messages.success(request, f"Order #ORD-{order.pk} rejected.")
    except PaymentError as exc:
        messages.error(request, str(exc))
    return redirect("adminpanel:orders")


# ---------------------------------------------------------------------------
# Payments
# ---------------------------------------------------------------------------
@admin_required
def payments(request):
    qs = Payment.objects.select_related("buyer", "order", "order__product").order_by("-created_at")
    status_filter = (request.GET.get("status") or "").strip()
    search = (request.GET.get("q") or "").strip()
    if status_filter:
        qs = qs.filter(status=status_filter)
    if search:
        qs = qs.filter(
            Q(mpesa_receipt__icontains=search)
            | Q(phone_number__icontains=search)
            | Q(buyer__username__icontains=search)
            | Q(order_reference__icontains=search)
        )
    return render_admin(request, "payments.html", {
        "page_obj": paginate(qs, request),
        "search": search, "status": status_filter,
    })


# ---------------------------------------------------------------------------
# Deliveries
# ---------------------------------------------------------------------------
@admin_required
def deliveries(request):
    qs = TransportRequest.objects.select_related(
        "farmer", "buyer", "product", "assigned_driver__user"
    ).order_by("-created_at")
    status_filter = (request.GET.get("status") or "").strip()
    if status_filter:
        qs = qs.filter(transport_status=status_filter)
    return render_admin(request, "deliveries.html", {
        "page_obj": paginate(qs, request),
        "status": status_filter,
        "statuses": TransportRequest.Status.choices,
    })


# ---------------------------------------------------------------------------
# Analytics
# ---------------------------------------------------------------------------
@admin_required
def analytics(request):
    today = timezone.localdate()
    days = int(request.GET.get("days") or 180)
    days = days if days in {30, 90, 180, 365} else 180
    start_date = today - timedelta(days=days)

    # User registrations per month
    reg_rows = (
        User.objects.filter(date_joined__date__gte=start_date)
        .annotate(month=TruncMonth("date_joined"))
        .values("month")
        .annotate(total=Count("id"))
        .order_by("month")
    )
    # Revenue per month (successful payments only)
    rev_rows = (
        Payment.objects.filter(status=Payment.Status.SUCCESS, completed_at__date__gte=start_date)
        .annotate(month=TruncMonth("completed_at"))
        .values("month")
        .annotate(revenue=Sum("amount"), transactions=Count("id"))
        .order_by("month")
    )
    # Orders per status
    order_status = (
        Order.objects.values("status").annotate(total=Count("id")).order_by("-total")
    )
    # Top products by order volume
    top_products = (
        Order.objects.values("product__name", "product__category")
        .annotate(units=Sum("quantity_kg"), orders=Count("id"), revenue=Sum("total_price"))
        .order_by("-revenue")[:10]
    )
    # Products per category
    category_counts = (
        Product.objects.exclude(category="")
        .values("category").annotate(total=Count("id")).order_by("-total")[:10]
    )
    # Seller performance: revenue per farmer
    seller_perf = (
        Order.objects.filter(payment_status=Order.PaymentStatus.PAID)
        .values("product__farmer__username")
        .annotate(orders=Count("id"), revenue=Sum("total_price"))
        .order_by("-revenue")[:10]
    )

    import json
    return render_admin(request, "analytics.html", {
        "days": days,
        "reg_labels": json.dumps([r["month"].strftime("%b %Y") for r in reg_rows]),
        "reg_data": json.dumps([r["total"] for r in reg_rows]),
        "rev_labels": json.dumps([r["month"].strftime("%b %Y") for r in rev_rows]),
        "rev_data": json.dumps([float(r["revenue"] or 0) for r in rev_rows]),
        "order_status": list(order_status),
        "top_products": list(top_products),
        "category_counts": list(category_counts),
        "seller_perf": list(seller_perf),
    })


# ---------------------------------------------------------------------------
# Messages moderation
# ---------------------------------------------------------------------------
@admin_required
def message_list(request):
    qs = Message.objects.select_related("sender", "recipient", "product").order_by("-created_at")
    search = (request.GET.get("q") or "").strip()
    if search:
        qs = qs.filter(Q(body__icontains=search) | Q(sender__username__icontains=search) | Q(recipient__username__icontains=search))
    return render_admin(request, "messages.html", {
        "page_obj": paginate(qs, request), "search": search,
    })


# ---------------------------------------------------------------------------
# Notifications
# ---------------------------------------------------------------------------
@admin_required
def notifications(request):
    qs = PaymentNotification.objects.filter(recipient=request.user).select_related("order").order_by("-created_at")
    if request.method == "POST" and request.POST.get("mark_all"):
        qs.filter(is_read=False).update(is_read=True)
        messages.success(request, "All notifications marked as read.")
        return redirect("adminpanel:notifications")
    return render_admin(request, "notifications.html", {"page_obj": paginate(qs, request)})


@admin_required
@require_POST
def notification_read(request, pk):
    PaymentNotification.objects.filter(pk=pk, recipient=request.user).update(is_read=True)
    return redirect("adminpanel:notifications")


# ---------------------------------------------------------------------------
# Product Image Library
# ---------------------------------------------------------------------------
@admin_required
def image_library(request):
    qs = ProductImage.objects.all().order_by("category", "title")
    category = (request.GET.get("category") or "").strip()
    search = (request.GET.get("q") or "").strip()
    active = (request.GET.get("active") or "").strip()
    if category:
        qs = qs.filter(category=category)
    if search:
        qs = qs.filter(Q(title__icontains=search) | Q(keywords__icontains=search))
    if active == "1":
        qs = qs.filter(is_active=True)
    elif active == "0":
        qs = qs.filter(is_active=False)
    return render_admin(request, "image_library.html", {
        "page_obj": paginate(qs, request),
        "category": category, "search": search, "active": active,
        "categories": ProductImage.Category.choices,
    })


@admin_required
def image_library_add(request):
    if request.method == "POST":
        image_file = request.FILES.get("image")
        title = (request.POST.get("title") or "").strip()
        if not image_file or not title:
            messages.error(request, "Title and image file are required.")
            return redirect("adminpanel:image_library_add")
        ProductImage.objects.create(
            title=title,
            category=request.POST.get("category") or ProductImage.Category.OTHER,
            keywords=(request.POST.get("keywords") or "").strip(),
            image=image_file,
            source=(request.POST.get("source") or "").strip(),
            license_note=(request.POST.get("license_note") or "").strip(),
            attribution=(request.POST.get("attribution") or "").strip(),
        )
        messages.success(request, f"Image '{title}' added to the library.")
        return redirect("adminpanel:image_library")
    return render_admin(request, "image_library_form.html", {
        "categories": ProductImage.Category.choices,
        "editing": None,
    })


@admin_required
def image_library_edit(request, pk):
    entry = get_object_or_404(ProductImage, pk=pk)
    if request.method == "POST":
        entry.title = (request.POST.get("title") or entry.title).strip()
        entry.category = request.POST.get("category") or entry.category
        entry.keywords = (request.POST.get("keywords") or "").strip()
        entry.source = (request.POST.get("source") or "").strip()
        entry.license_note = (request.POST.get("license_note") or "").strip()
        entry.attribution = (request.POST.get("attribution") or "").strip()
        new_file = request.FILES.get("image")
        if new_file:
            entry.image = new_file
        entry.save()
        messages.success(request, f"Image '{entry.title}' updated.")
        return redirect("adminpanel:image_library")
    return render_admin(request, "image_library_form.html", {
        "categories": ProductImage.Category.choices,
        "editing": entry,
    })


@admin_required
@require_POST
def image_library_toggle(request, pk):
    entry = get_object_or_404(ProductImage, pk=pk)
    entry.is_active = not entry.is_active
    entry.save(update_fields=["is_active"])
    messages.success(request, f"'{entry.title}' is now {'active' if entry.is_active else 'hidden from farmers'}. ")
    return redirect("adminpanel:image_library")


@admin_required
@require_POST
def image_library_delete(request, pk):
    entry = get_object_or_404(ProductImage, pk=pk)
    title = entry.title
    entry.image.delete(save=False)
    entry.delete()
    messages.success(request, f"Image '{title}' removed from the library.")
    return redirect("adminpanel:image_library")


# ---------------------------------------------------------------------------
# Settings
# ---------------------------------------------------------------------------
@admin_required
def settings_page(request):
    from django.conf import settings as dj_settings
    return render_admin(request, "settings.html", {
        "mpesa_mode": dj_settings.MPESA_MODE,
        "mpesa_configured": mpesa.is_configured(),
        "mpesa_missing": mpesa.required_settings(),
        "mpesa_environment": mpesa._base_url(),
        "delivery_fee": dj_settings.DELIVERY_FEE_KSH,
    })

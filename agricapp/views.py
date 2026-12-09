from django.shortcuts import render

# Create your views here.
def index(request):
    return render(request, 'index.html')
from datetime import timedelta
import random

from django.contrib.auth import get_user_model
from django.db import transaction
from django.db.models import Count, F, Q, Sum
from django.db.models.functions import Coalesce, TruncMonth
from django.utils import timezone
from rest_framework import generics, permissions, serializers, status, viewsets
from rest_framework.views import APIView
from rest_framework.response import Response
from rest_framework.decorators import action

from .models import (
    DeliveryUpdate,
    DiseaseReport,
    DriverProfile,
    ExpertQuestion,
    FarmingTip,
    FavoriteFarm,
    MarketPrice,
    Message,
    Order,
    OrderApprovalAudit,
    PasswordResetCode,
    Payment,
    PaymentNotification,
    Product,
    TransportAssignment,
    TransportRequest,
    Vehicle,
    WeatherAlert,
)
from .permissions import IsFarmer, IsOwnerOrReadOnly, IsAdmin
from .serializers import (
    DiseaseReportSerializer,
    ExpertQuestionSerializer,
    FarmingTipSerializer,
    FavoriteFarmSerializer,
    MarketPriceSerializer,
    MessageSerializer,
    OrderSerializer,
    OrderStatusUpdateSerializer,
    ProductSerializer,
    RegisterSerializer,
    TransportRequestSerializer,
    WeatherAlertSerializer,
    UserSerializer,
)
from .services.disease_detection import classify_leaf_image

User = get_user_model()

from rest_framework_simplejwt.serializers import TokenObtainPairSerializer
from rest_framework_simplejwt.views import TokenObtainPairView
from django.core.mail import send_mail

class CustomTokenObtainPairSerializer(TokenObtainPairSerializer):
    @classmethod
    def get_token(cls, user):
        token = super().get_token(user)
        token['username'] = user.username
        token['role'] = user.role
        return token

    def validate(self, attrs):
        # Allow login with email address instead of username
        login_value = attrs.get(self.username_field, "")
        if "@" in login_value:
            user = User.objects.filter(email=login_value.lower()).first()
            if user:
                attrs[self.username_field] = user.username
        data = super().validate(attrs)
        data['user'] = {
            'id': self.user.id,
            'username': self.user.username,
            'email': self.user.email,
            'role': self.user.role,
            'location': self.user.location,
            'country': self.user.country,
            'phone': self.user.phone,
        }
        return data

class CustomTokenObtainPairView(TokenObtainPairView):
    serializer_class = CustomTokenObtainPairSerializer
    permission_classes = [permissions.AllowAny]

class PasswordResetRequestView(APIView):
    permission_classes = [permissions.AllowAny]

    def post(self, request):
        email = request.data.get("email", "").strip().lower()
        if not email:
            return Response({"detail": "Email is required."}, status=status.HTTP_400_BAD_REQUEST)

        user = User.objects.filter(email=email).first()
        if not user:
            return Response(
                {"detail": "If an account with that email exists, a verification code has been sent."},
                status=status.HTTP_200_OK,
            )

        code = f"{random.randint(100000, 999999)}"
        PasswordResetCode.objects.filter(user=user, is_used=False).update(is_used=True)
        PasswordResetCode.objects.create(user=user, code=code)

        print("\n" + "=" * 60)
        print(f"PASSWORD RESET CODE for {user.email}: {code}")
        print("=" * 60 + "\n")

        try:
            send_mail(
                "Your Smart Agric Password Reset Code",
                f"Hi {user.username},\n\nYour password reset verification code is: {code}\n\n"
                f"This code expires in 15 minutes.\n\nThanks,\nSmart Agric Team",
                "noreply@smartagric.co.ke",
                [user.email],
                fail_silently=True,
            )
        except Exception:
            pass

        return Response(
            {"detail": "A verification code has been sent to your email address."},
            status=status.HTTP_200_OK,
        )


class PasswordResetConfirmView(APIView):
    permission_classes = [permissions.AllowAny]

    def post(self, request):
        email = request.data.get("email", "").strip().lower()
        code = request.data.get("code", "").strip()
        new_password = request.data.get("new_password")

        if not email or not code or not new_password:
            return Response(
                {"detail": "Email, verification code, and new password are all required."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        if len(new_password) < 8:
            return Response(
                {"detail": "Password must be at least 8 characters."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        user = User.objects.filter(email=email).first()
        if not user:
            return Response({"detail": "Invalid email or verification code."}, status=status.HTTP_400_BAD_REQUEST)

        cutoff = timezone.now() - timedelta(minutes=15)
        reset_code = PasswordResetCode.objects.filter(
            user=user, code=code, is_used=False, created_at__gte=cutoff
        ).first()

        if not reset_code:
            return Response({"detail": "Invalid or expired verification code."}, status=status.HTTP_400_BAD_REQUEST)

        user.set_password(new_password)
        user.save()
        reset_code.is_used = True
        reset_code.save(update_fields=["is_used"])

        return Response({"detail": "Password has been reset successfully."}, status=status.HTTP_200_OK)


# ---------------------------------------------------------------------------
# Auth
# ---------------------------------------------------------------------------
class RegisterView(generics.CreateAPIView):
    """POST /api/auth/register/  — creates a buyer or farmer account.
    Log in afterwards via /api/auth/login/ (SimpleJWT) to get a token.
    """
    queryset = User.objects.all()
    serializer_class = RegisterSerializer
    permission_classes = [permissions.AllowAny]


# ---------------------------------------------------------------------------
# Marketplace / My Products
# ---------------------------------------------------------------------------
class ProductViewSet(viewsets.ModelViewSet):
    """
    GET  /api/products/                 — marketplace search (Search Produce)
    GET  /api/products/?search=&location=&ordering=price_per_kg
    GET  /api/products/mine/            — the logged-in farmer's own listings
    POST /api/products/                 — add a new product (farmer only)
    """
    queryset = Product.objects.filter(is_approved=True).exclude(status=Product.Status.REMOVED)
    serializer_class = ProductSerializer
    permission_classes = [IsFarmer, IsOwnerOrReadOnly]
    filterset_fields = ["location", "category", "status"]
    search_fields = ["name", "category", "description"]
    ordering_fields = ["price_per_kg", "created_at"]

    @action(detail=False, methods=["get"], permission_classes=[permissions.IsAuthenticated])
    def mine(self, request):
        qs = Product.objects.filter(farmer=request.user)
        page = self.paginate_queryset(qs)
        serializer = self.get_serializer(page or qs, many=True)
        return self.get_paginated_response(serializer.data) if page is not None else Response(serializer.data)


# ---------------------------------------------------------------------------
# Orders
# ---------------------------------------------------------------------------
class OrderViewSet(viewsets.ModelViewSet):
    """
    GET  /api/orders/                — My Orders (buyer) — auto-scoped to request.user
    GET  /api/orders/incoming/        — Incoming Approved Orders (farmer)
    POST /api/orders/                — place an order (buyer only)
    PATCH /api/orders/{id}/status/    — update delivery status (farmer only, after payment & admin approval)
    """
    serializer_class = OrderSerializer
    permission_classes = [permissions.IsAuthenticated]
    filterset_fields = ["status", "payment_status", "approval_status"]

    def get_queryset(self):
        user = self.request.user
        if user.role == User.Role.FARMER:
            return Order.objects.filter(
                product__farmer=user,
                approval_status=Order.ApprovalStatus.APPROVED,
            ).select_related("product", "buyer", "approved_by")
        return Order.objects.filter(buyer=user).select_related("product", "product__farmer", "approved_by")

    @action(detail=False, methods=["get"])
    def incoming(self, request):
        qs = Order.objects.filter(
            product__farmer=request.user,
            approval_status=Order.ApprovalStatus.APPROVED,
        ).select_related("product", "buyer", "approved_by")
        page = self.paginate_queryset(qs)
        serializer = self.get_serializer(page or qs, many=True)
        return self.get_paginated_response(serializer.data) if page is not None else Response(serializer.data)

    @action(detail=True, methods=["patch"], url_path="status")
    def update_status(self, request, pk=None):
        order = self.get_object()
        if order.product.farmer != request.user:
            return Response({"detail": "Only the farmer who owns this product can update its status."},
                             status=status.HTTP_403_FORBIDDEN)
        serializer = OrderStatusUpdateSerializer(order, data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        serializer.save()
        return Response(OrderSerializer(order).data)


# ---------------------------------------------------------------------------
# Favorite Farms
# ---------------------------------------------------------------------------
class FavoriteFarmViewSet(viewsets.ModelViewSet):
    serializer_class = FavoriteFarmSerializer
    permission_classes = [permissions.IsAuthenticated]

    def get_queryset(self):
        return FavoriteFarm.objects.filter(buyer=self.request.user)


# ---------------------------------------------------------------------------
# Messages ("Contact Farmer")
# ---------------------------------------------------------------------------
class MessageViewSet(viewsets.ModelViewSet):
    serializer_class = MessageSerializer
    permission_classes = [permissions.IsAuthenticated]
    # PATCH is needed by "Mark read" in the inbox.
    http_method_names = ["get", "post", "patch", "head", "options"]

    def get_queryset(self):
        user = self.request.user
        return Message.objects.filter(sender=user) | Message.objects.filter(recipient=user)


# ---------------------------------------------------------------------------
# Farming Tips / Weather Alerts / Market Prices — read-only reference data
# ---------------------------------------------------------------------------
class FarmingTipViewSet(viewsets.ReadOnlyModelViewSet):
    queryset = FarmingTip.objects.filter(is_active=True)
    serializer_class = FarmingTipSerializer
    permission_classes = [permissions.AllowAny]
    filterset_fields = ["region"]


class WeatherAlertViewSet(viewsets.ReadOnlyModelViewSet):
    serializer_class = WeatherAlertSerializer
    permission_classes = [permissions.AllowAny]
    filterset_fields = ["region", "severity"]

    def get_queryset(self):
        now = timezone.now()
        return WeatherAlert.objects.filter(starts_at__lte=now).filter(
            Q(ends_at__isnull=True) | Q(ends_at__gte=now)
        )


class MarketPriceViewSet(viewsets.ReadOnlyModelViewSet):
    queryset = MarketPrice.objects.all()
    serializer_class = MarketPriceSerializer
    permission_classes = [permissions.AllowAny]
    filterset_fields = ["crop_name", "region"]


# ---------------------------------------------------------------------------
# AI Disease Detection
# ---------------------------------------------------------------------------
class DiseaseReportViewSet(viewsets.ModelViewSet):
    """
    POST /api/disease-reports/  — upload a leaf photo (multipart 'image')
    Runs it through core.services.disease_detection and stores the result.
    """
    serializer_class = DiseaseReportSerializer
    permission_classes = [permissions.IsAuthenticated]
    http_method_names = ["get", "post", "head", "options"]

    def get_queryset(self):
        return DiseaseReport.objects.filter(farmer=self.request.user)

    def perform_create(self, serializer):
        report = serializer.save()
        prediction = classify_leaf_image(report.image)
        report.predicted_label = prediction.label
        report.confidence = prediction.confidence
        report.recommendation = prediction.recommendation
        report.save(update_fields=["predicted_label", "confidence", "recommendation"])


# ---------------------------------------------------------------------------
# Expert Help
# ---------------------------------------------------------------------------
class ExpertQuestionViewSet(viewsets.ModelViewSet):
    serializer_class = ExpertQuestionSerializer
    permission_classes = [permissions.IsAuthenticated]
    http_method_names = ["get", "post", "head", "options"]

    def get_queryset(self):
        user = self.request.user
        if user.role == User.Role.ADMIN or user.is_staff:
            return ExpertQuestion.objects.all()
        return ExpertQuestion.objects.filter(asked_by=user)

    def perform_create(self, serializer):
        question_text = serializer.validated_data.get('question', '').lower()
        if 'blight' in question_text:
            answer = "AI Agronomist: This looks like Leaf Blight. We recommend removing infected leaves, applying copper-based fungicides, and avoiding overhead watering to keep foliage dry."
        elif 'wilt' in question_text:
            answer = "AI Agronomist: Bacterial wilt is highly contagious. Crop rotation, using certified disease-free seeds, and removing infected plants immediately are crucial."
        elif 'fertilizer' in question_text or 'nitrogen' in question_text:
            answer = "AI Agronomist: To address soil nutrients, try organic compost, well-rotted manure, or nitrogen-rich fertilizers applied around the root zone."
        elif 'pest' in question_text or 'insect' in question_text or 'aphid' in question_text:
            answer = "AI Agronomist: Organic neem oil sprays or insecticidal soaps work wonders on aphids and pests. Ensure you spray during the cooler parts of the day."
        else:
            answer = "AI Agronomist: Thank you for your question. For the best yields, monitor soil moisture levels, maintain proper plant spacing, and ensure adequate sunlight. A verified agronomist will review this shortly."

        serializer.save(
            asked_by=self.request.user,
            answer=answer,
            status=ExpertQuestion.Status.ANSWERED,
            answered_at=timezone.now()
        )



# ---------------------------------------------------------------------------
# Dashboard aggregates
# ---------------------------------------------------------------------------
class SalesAnalyticsView(APIView):
    """GET /api/analytics/sales/  — powers the farmer's Sales Analytics chart:
    only verified paid orders are counted (never unpaid/failed), and paid sales
    are distinguished from admin-approved orders."""
    permission_classes = [permissions.IsAuthenticated]

    def get(self, request):
        if request.user.role != User.Role.FARMER:
            return Response({"detail": "Sales analytics are only available to farmer accounts."},
                             status=status.HTTP_403_FORBIDDEN)

        six_months_ago = timezone.now() - timedelta(days=180)
        all_paid_orders = Order.objects.filter(
            product__farmer=request.user,
            payment_status=Order.PaymentStatus.PAID,
        )
        paid_recent = all_paid_orders.filter(
            Q(paid_at__gte=six_months_ago) | Q(paid_at__isnull=True, created_at__gte=six_months_ago)
        )
        approved_orders = all_paid_orders.filter(approval_status=Order.ApprovalStatus.APPROVED)
        pending_approval_orders = all_paid_orders.filter(approval_status=Order.ApprovalStatus.PENDING)

        monthly = (
            paid_recent.annotate(effective_date=Coalesce("paid_at", "created_at"))
            .annotate(month=TruncMonth("effective_date"))
            .values("month")
            .annotate(income=Sum("total_price"))
            .order_by("month")
        )
        monthly_approved = (
            paid_recent.filter(approval_status=Order.ApprovalStatus.APPROVED)
            .annotate(effective_date=Coalesce("paid_at", "created_at"))
            .annotate(month=TruncMonth("effective_date"))
            .values("month")
            .annotate(income=Sum("total_price"))
            .order_by("month")
        )

        top_crop = (
            all_paid_orders.values(name=F("product__name"))
            .annotate(units_sold=Sum("quantity_kg"))
            .order_by("-units_sold")
            .first()
        )

        paid_total = all_paid_orders.aggregate(total=Sum("total_price"))["total"] or 0
        approved_total = approved_orders.aggregate(total=Sum("total_price"))["total"] or 0

        return Response({
            "monthly_income": [
                {"month": row["month"].strftime("%b"), "income": row["income"]} for row in monthly if row["month"]
            ],
            "monthly_approved_income": [
                {"month": row["month"].strftime("%b"), "income": row["income"]} for row in monthly_approved if row["month"]
            ],
            "total_income": paid_total,
            "paid_sales_total": paid_total,
            "approved_sales_total": approved_total,
            "paid_orders_count": all_paid_orders.count(),
            "approved_orders_count": approved_orders.count(),
            "pending_approval_count": pending_approval_orders.count(),
            "top_crop": top_crop["name"] if top_crop else None,
        })


class DashboardSummaryView(APIView):
    """GET /api/dashboard/summary/ — powers the small stat boxes:
    Buyer Insights (My Orders / Favorite Farmers / Messages) and the
    farmer equivalent, in one call so the homepage loads in a single request.
    Drivers get the job/earning/delivery numbers of their dashboard.
    """
    permission_classes = [permissions.IsAuthenticated]

    def get(self, request):
        user = request.user
        if user.role == User.Role.ADMIN or user.is_staff:
            today = timezone.localdate()
            month_start = today.replace(day=1)
            registrations = (
                User.objects.filter(date_joined__date__gte=today - timedelta(days=179))
                .annotate(day=TruncMonth("date_joined"))
                .values("day")
                .annotate(count=Count("id"))
                .order_by("day")
            )
            orders_by_status = {
                row["status"]: row["count"]
                for row in Order.objects.values("status").annotate(count=Count("id"))
            }
            paid_orders = Order.objects.filter(payment_status=Order.PaymentStatus.PAID)
            completed_deliveries = TransportRequest.objects.filter(
                transport_status__in=[TransportRequest.Status.DELIVERED, TransportRequest.Status.COMPLETED]
            ).count()
            return Response({
                "role": "admin",
                "total_users": User.objects.count(),
                "total_farmers": User.objects.filter(role=User.Role.FARMER).count(),
                "total_buyers": User.objects.filter(role=User.Role.BUYER).count(),
                "total_drivers": User.objects.filter(role=User.Role.DRIVER).count(),
                "pending_driver_verifications": User.objects.filter(
                    role=User.Role.DRIVER,
                    driver_profile__verification_status=DriverProfile.VerificationStatus.PENDING,
                ).count(),
                "total_products": Product.objects.count(),
                "total_orders": Order.objects.count(),
                "pending_orders": Order.objects.filter(
                    status__in=[Order.Status.PENDING, Order.Status.PENDING_ADMIN_APPROVAL]
                ).count(),
                "completed_deliveries": completed_deliveries,
                "pending_questions": ExpertQuestion.objects.filter(status=ExpertQuestion.Status.OPEN).count(),
                "pending_approvals": Order.objects.filter(
                    payment_status=Order.PaymentStatus.PAID,
                    approval_status=Order.ApprovalStatus.PENDING,
                ).count(),
                "collected_total": Payment.objects.filter(
                    status=Payment.Status.SUCCESS
                ).aggregate(total=Sum("amount"))["total"] or 0,
                "collected_today": Payment.objects.filter(
                    status=Payment.Status.SUCCESS, completed_at__date=today
                ).aggregate(total=Sum("amount"))["total"] or 0,
                "collected_this_month": Payment.objects.filter(
                    status=Payment.Status.SUCCESS, completed_at__date__gte=month_start
                ).aggregate(total=Sum("amount"))["total"] or 0,
                "unread_notifications": PaymentNotification.objects.filter(
                    recipient=user, is_read=False
                ).count(),
                "order_status_counts": orders_by_status,
                "registration_trend": [
                    {"month": row["day"].strftime("%b %Y"), "count": row["count"]}
                    for row in registrations if row["day"]
                ],
                "recent_orders": list(
                    Order.objects.select_related("buyer", "product", "product__farmer")
                    .order_by("-created_at")[:8]
                    .values(
                        "id", "status", "payment_status", "grand_total", "created_at",
                        "buyer__username", "product__name", "product__farmer__username",
                    )
                ),
            })

    def patch(self, request):
        ""Allow administrators to activate/deactivate accounts without changing credentials."""
        user_id = request.data.get("user_id")
        is_active = request.data.get("is_active")
        if user_id is None or not isinstance(is_active, bool):
            return Response(
                {"detail": "Provide user_id and a boolean is_active value."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        target = User.objects.filter(pk=user_id).first()
        if target is None:
            return Response({"detail": "User not found."}, status=status.HTTP_404_NOT_FOUND)
        if target.pk == request.user.pk and not is_active:
            return Response(
                {"detail": "You cannot deactivate your own administrator account."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        target.is_active = is_active
        target.save(update_fields=["is_active"])
        return Response({"id": target.pk, "is_active": target.is_active})

class AdminReportsView(APIView):
    ""Real order/payment summaries for the administrator overview charts."""
    permission_classes = [IsAdmin]

    def get(self, request):
        today = timezone.localdate()
        start = today - timedelta(days=179)
        payments_by_month = (
            Payment.objects.filter(status=Payment.Status.SUCCESS, completed_at__date__gte=start)
            .annotate(month=TruncMonth("completed_at"))
            .values("month")
            .annotate(revenue=Sum("amount"), transactions=Count("id"))
            .order_by("month")
        )
        listings_by_month = (
            Product.objects.filter(created_at__date__gte=start)
            .annotate(month=TruncMonth("created_at"))
            .values("month")
            .annotate(listings=Count("id"))
            .order_by("month")
        )
        drivers = DriverProfile.objects.all()
        completed = TransportRequest.objects.filter(
            transport_status__in=[TransportRequest.Status.DELIVERED, TransportRequest.Status.COMPLETED]
        ).count()
        all_deliveries = TransportRequest.objects.exclude(
            transport_status=TransportRequest.Status.CANCELLED
        ).count()
        return Response({
            "sales_trend": [
                {"month": row["month"].strftime("%b %Y"), "revenue": str(row["revenue"] or 0),
                 "transactions": row["transactions"]}
                for row in payments_by_month if row["month"]
            ],
            "listing_trend": [
                {"month": row["month"].strftime("%b %Y"), "listings": row["listings"]}
                for row in listings_by_month if row["month"]
            ],
            "delivery_performance": {
                "completed": completed,
                "total": all_deliveries,
                "completion_rate": round(completed / all_deliveries * 100, 1) if all_deliveries else 0,
            },
            "driver_activity": {
                "verified": drivers.filter(verification_status=DriverProfile.VerificationStatus.VERIFIED).count(),
                "pending": drivers.filter(verification_status=DriverProfile.VerificationStatus.PENDING).count(),
                "suspended": drivers.filter(verification_status=DriverProfile.VerificationStatus.SUSPENDED).count(),
            },
        })

class AdminDriverViewSet(viewsets.ReadOnlyModelViewSet):
    ""Administrator driver directory and document-verification actions."""
    queryset = DriverProfile.objects.select_related("user").prefetch_related("vehicles").order_by("-created_at")
    permission_classes = [IsAdmin]

    def list(self, request, *args, **kwargs):
        queryset = self.get_queryset()
        status_filter = request.query_params.get("verification_status")
        search = (request.query_params.get("search") or "").strip()
        if status_filter:
            queryset = queryset.filter(verification_status=status_filter)
        if search:
            queryset = queryset.filter(
                Q(user__username__icontains=search) | Q(user__email__icontains=search)
                | Q(county__icontains=search) | Q(town__icontains=search)
            )
        return Response([{
            "id": driver.id,
            "user_id": driver.user_id,
            "name": driver.user.get_full_name() or driver.user.username,
            "email": driver.user.email,
            "phone": driver.user.phone,
            "county": driver.county,
            "town": driver.town,
            "license_class": driver.driving_license_class,
            "license_expiry": driver.driving_license_expiry,
            "verification_status": driver.verification_status,
            "national_id_document": driver.national_id_document.url if driver.national_id_document else None,
            "driving_license_photo": driver.driving_license_photo.url if driver.driving_license_photo else None,
            "vehicle_logbook": driver.vehicle_logbook.url if driver.vehicle_logbook else None,
            "insurance_document": driver.insurance_document.url if driver.insurance_document else None,
            "vehicles": [{
                "registration_number": vehicle.registration_number,
                "vehicle_type": vehicle.get_vehicle_type_display(),
                "capacity_kg": vehicle.max_capacity_kg,
            } for vehicle in driver.vehicles.all()],
        } for driver in queryset])

    @action(detail=True, methods=["post"])
    def verify(self, request, pk=None):
        driver = self.get_object()
        decision = request.data.get("decision")
        if decision not in {DriverProfile.VerificationStatus.VERIFIED, DriverProfile.VerificationStatus.REJECTED}:
            return Response({"detail": "Decision must be verified or rejected."}, status=status.HTTP_400_BAD_REQUEST)
        driver.verification_status = decision
        driver.verified_by = request.user
        driver.verified_at = timezone.now() if decision == DriverProfile.VerificationStatus.VERIFIED else None
        driver.rejection_reason = (request.data.get("reason") or "").strip()
        driver.save(update_fields=["verification_status", "verified_by", "verified_at", "rejection_reason", "updated_at"])
        return Response({"id": driver.id, "verification_status": driver.verification_status})

class AdminFarmerViewSet(viewsets.ReadOnlyModelViewSet):
    ""Administrator farmer verification queue."""
    queryset = User.objects.filter(role=User.Role.FARMER).select_related("farmer_profile").order_by("-date_joined")
    serializer_class = UserSerializer
    permission_classes = [IsAdmin]

    @action(detail=True, methods=["post"])
    def verify(self, request, pk=None):
        farmer = self.get_object()
        decision = request.data.get("decision")
        if decision not in {"approved", "rejected"}:
            return Response({"detail": "Decision must be approved or rejected."}, status=status.HTTP_400_BAD_REQUEST)
        farmer.verification_status = decision
        farmer.is_verified = decision == "approved"
        farmer.verified_by = request.user
        farmer.verified_at = timezone.now() if farmer.is_verified else None
        farmer.verification_rejection_reason = (request.data.get("reason") or "").strip()
        farmer.save(update_fields=["verification_status", "is_verified", "verified_by", "verified_at", "verification_rejection_reason"])
        return Response(self.get_serializer(farmer).data)

class AdminUserViewSet(viewsets.ModelViewSet):
    queryset = User.objects.all().order_by('-date_joined')
    serializer_class = UserSerializer
    permission_classes = [IsAdmin]
    filterset_fields = ["role", "is_verified"]
    search_fields = ["username", "email", "phone"]

    def partial_update(self, request, *args, **kwargs):
        user = self.get_object()
        if user.pk == request.user.pk and request.data.get("is_active") is False:
            return Response({"detail": "You cannot deactivate your own administrator account."}, status=status.HTTP_400_BAD_REQUEST)
        serializer = self.get_serializer(user, data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        user.is_active = serializer.validated_data.get("is_active", user.is_active)
        user.save(update_fields=["is_active"])
        return Response(self.get_serializer(user).data)

    @action(detail=True, methods=["patch"])
    def verify(self, request, pk=None):
        user = self.get_object()
        if user.role not in {User.Role.FARMER, User.Role.DRIVER}:
            return Response({"detail": "Only farmer and driver accounts require verification."}, status=status.HTTP_400_BAD_REQUEST)
        user.is_verified = not user.is_verified
        user.verification_status = "approved" if user.is_verified else "rejected"
        user.verified_by = request.user
        user.verified_at = timezone.now() if user.is_verified else None
        user.save(update_fields=["is_verified", "verification_status", "verified_by", "verified_at"])
        return Response(self.get_serializer(user).data)

    @action(detail=True, methods=["get"])
    def profile(self, request, pk=None):
        user = self.get_object()
        payload = self.get_serializer(user).data
        if user.role == User.Role.FARMER and hasattr(user, "farmer_profile"):
            profile = user.farmer_profile
            payload["profile"] = {
                "farm_name": profile.farm_name,
                "bio": profile.bio,
                "county": profile.county,
                "farm_location": profile.farm_location,
                "national_id_document": profile.national_id_document.url if profile.national_id_document else None,
                "farm_photo": profile.farm_photo.url if profile.farm_photo else None,
            }
        elif user.role == User.Role.DRIVER and hasattr(user, "driver_profile"):
            profile = user.driver_profile
            payload["profile"] = {
                "county": profile.county, "town": profile.town,
                "license_class": profile.driving_license_class,
                "license_expiry": profile.driving_license_expiry,
                "national_id_document": profile.national_id_document.url if profile.national_id_document else None,
                "driving_license_photo": profile.driving_license_photo.url if profile.driving_license_photo else None,
                "vehicle_logbook": profile.vehicle_logbook.url if profile.vehicle_logbook else None,
                "insurance_document": profile.insurance_document.url if profile.insurance_document else None,
            }
        elif user.role == User.Role.BUYER and hasattr(user, "buyer_profile"):
            profile = user.buyer_profile
            payload["profile"] = {"county": profile.county, "category": profile.buyer_category}
        return Response(payload)

    @action(detail=True, methods=["patch"])
    def verify(self, request, pk=None):
        user = self.get_object()
        if user.role not in {User.Role.FARMER, User.Role.DRIVER}:
            return Response({"detail": "Only farmer and driver accounts require verification."}, status=status.HTTP_400_BAD_REQUEST)
        decision = request.data.get("decision")
        if decision not in {"approved", "rejected"}:
            return Response({"detail": "Decision must be approved or rejected."}, status=status.HTTP_400_BAD_REQUEST)
        user.is_verified = decision == "approved"
        user.verification_status = decision
        user.verified_by = request.user
        user.verified_at = timezone.now() if user.is_verified else None
        user.verification_rejection_reason = (request.data.get("reason") or "").strip()
        user.save(update_fields=["is_verified", "verification_status", "verified_by", "verified_at", "verification_rejection_reason"])
        if user.role == User.Role.DRIVER and hasattr(user, "driver_profile"):
            profile = user.driver_profile
            profile.verification_status = "verified" if user.is_verified else "rejected"
            profile.verified_by = request.user
            profile.verified_at = user.verified_at
            profile.rejection_reason = user.verification_rejection_reason
            profile.save(update_fields=["verification_status", "verified_by", "verified_at", "rejection_reason", "updated_at"])
        return Response(self.get_serializer(user).data)

    @action(detail=True, methods=["get"])
    def profile(self, request, pk=None):
        user = self.get_object()
        payload = self.get_serializer(user).data
        if user.role == User.Role.FARMER and hasattr(user, "farmer_profile"):
            profile = user.farmer_profile
            payload["profile"] = {
                "farm_name": profile.farm_name,
                "bio": profile.bio,
                "county": profile.county,
                "farm_location": profile.farm_location,
                "national_id_document": profile.national_id_document.url if profile.national_id_document else None,
                "farm_photo": profile.farm_photo.url if profile.farm_photo else None,
            }
        elif user.role == User.Role.DRIVER and hasattr(user, "driver_profile"):
            profile = user.driver_profile
            payload["profile"] = {
                "county": profile.county, "town": profile.town,
                "license_class": profile.driving_license_class,
                "license_expiry": profile.driving_license_expiry,
                "national_id_document": profile.national_id_document.url if profile.national_id_document else None,
                "driving_license_photo": profile.driving_license_photo.url if profile.driving_license_photo else None,
                "vehicle_logbook": profile.vehicle_logbook.url if profile.vehicle_logbook else None,
                "insurance_document": profile.insurance_document.url if profile.insurance_document else None,
            }
        elif user.role == User.Role.BUYER and hasattr(user, "buyer_profile"):
            profile = user.buyer_profile
            payload["profile"] = {"county": profile.county, "category": profile.buyer_category}
        return Response(payload)

    @action(detail=True, methods=["patch"])
    def verify(self, request, pk=None):
        user = self.get_object()
        if user.role not in {User.Role.FARMER, User.Role.DRIVER}:
            return Response({"detail": "Only farmer and driver accounts require verification."}, status=status.HTTP_400_BAD_REQUEST)
        decision = request.data.get("decision")
        if decision not in {"approved", "rejected"}:
            return Response({"detail": "Decision must be approved or rejected."}, status=status.HTTP_400_BAD_REQUEST)
        user.is_verified = decision == "approved"
        user.verification_status = decision
        user.verified_by = request.user
        user.verified_at = timezone.now() if user.is_verified else None
        user.verification_rejection_reason = (request.data.get("reason") or "").strip()
        user.save(update_fields=["is_verified", "verification_status", "verified_by", "verified_at", "verification_rejection_reason"])
        if user.role == User.Role.DRIVER and hasattr(user, "driver_profile"):
            profile = user.driver_profile
            profile.verification_status = "verified" if user.is_verified else "rejected"
            profile.verified_by = request.user
            profile.verified_at = user.verified_at
            profile.rejection_reason = user.verification_rejection_reason
            profile.save(update_fields=["verification_status", "verified_by", "verified_at", "rejection_reason", "updated_at"])
        return Response(self.get_serializer(user).data)

    @action(detail=True, methods=["get"])
    def profile(self, request, pk=None):
        user = self.get_object()
        payload = self.get_serializer(user).data
        if user.role == User.Role.FARMER and hasattr(user, "farmer_profile"):
            profile = user.farmer_profile
            payload["profile"] = {
                "farm_name": profile.farm_name,
                "bio": profile.bio,
                "county": profile.county,
                "farm_location": profile.farm_location,
                "national_id_document": profile.national_id_document.url if profile.national_id_document else None,
                "farm_photo": profile.farm_photo.url if profile.farm_photo else None,
            }
        elif user.role == User.Role.DRIVER and hasattr(user, "driver_profile"):
            profile = user.driver_profile
            payload["profile"] = {
                "county": profile.county, "town": profile.town,
                "license_class": profile.driving_license_class,
                "license_expiry": profile.driving_license_expiry,
                "national_id_document": profile.national_id_document.url if profile.national_id_document else None,
                "driving_license_photo": profile.driving_license_photo.url if profile.driving_license_photo else None,
                "vehicle_logbook": profile.vehicle_logbook.url if profile.vehicle_logbook else None,
                "insurance_document": profile.insurance_document.url if profile.insurance_document else None,
            }
        elif user.role == User.Role.BUYER and hasattr(user, "buyer_profile"):
            profile = user.buyer_profile
            payload["profile"] = {"county": profile.county, "category": profile.buyer_category}
        return Response(payload)

class AdminProductViewSet(viewsets.ModelViewSet):
        if user.role == User.Role.FARMER:
            products = Product.objects.filter(farmer=user)
            orders = Order.objects.filter(product__farmer=user)
            paid_orders = orders.filter(payment_status=Order.PaymentStatus.PAID)
            approved_orders = paid_orders.filter(approval_status=Order.ApprovalStatus.APPROVED)
            return Response({
                "role": "farmer",
                "display_name": user.get_full_name() or user.username,
                "farm_name": getattr(getattr(user, "farmer_profile", None), "farm_name", ""),
                "active_products": products.filter(status=Product.Status.ACTIVE).count(),
                "incoming_orders": approved_orders.count(),
                "pending_orders": approved_orders.filter(status=Order.Status.APPROVED).count(),
                "paid_orders": paid_orders.count(),
                "approved_orders": approved_orders.count(),
                "pending_approval_orders": paid_orders.filter(
                    approval_status=Order.ApprovalStatus.PENDING
                ).count(),
                "delivered_orders": approved_orders.filter(status=Order.Status.DELIVERED).count(),
                "total_income": paid_orders.aggregate(total=Sum("total_price"))["total"] or 0,
                "approved_income": approved_orders.aggregate(total=Sum("total_price"))["total"] or 0,
                "unread_notifications": PaymentNotification.objects.filter(
                    recipient=user, is_read=False
                ).count(),
            })
        if user.role == User.Role.DRIVER:
            profile = getattr(user, "driver_profile", None)
            if profile is None:
                return Response({
                    "role": "driver",
                    "has_profile": False,
                    "display_name": user.get_full_name() or user.username,
                    "verification_status": "pending",
                    "active_jobs": 0,
                    "available_jobs": TransportRequest.objects.filter(
                        transport_status=TransportRequest.Status.PENDING,
                        assigned_driver__isnull=True,
                    ).count(),
                    "completed_jobs": 0,
                    "total_earnings": 0,
                    "average_rating": 0,
                    "total_reviews": 0,
                    "vehicles": [],
                    "active_deliveries": [],
                    "available_deliveries": [],
                    "completed_deliveries": [],
                    "earnings": [],
                    "reviews": [],
                })

            active_states = [
                TransportRequest.Status.ACCEPTED,
                TransportRequest.Status.DRIVER_ASSIGNED,
                TransportRequest.Status.PICKUP_CONFIRMED,
                TransportRequest.Status.PICKED_UP,
                TransportRequest.Status.IN_TRANSIT,
            ]
            # Jobs this driver has already accepted or turned down
            taken_ids = TransportAssignment.objects.filter(
                driver=profile,
                assignment_status__in=[
                    TransportAssignment.AssignmentStatus.ACCEPTED,
                    TransportAssignment.AssignmentStatus.REQUESTED,
                ],
            ).values_list("transport_request_id", flat=True)

            open_jobs = TransportRequest.objects.filter(
                transport_status=TransportRequest.Status.PENDING,
                assigned_driver__isnull=True,
            ).exclude(id__in=taken_ids).select_related("product", "farmer", "buyer")

            active = TransportRequest.objects.filter(
                assigned_driver=profile, transport_status__in=active_states
            ).select_related("product", "buyer", "farmer")
            completed = TransportRequest.objects.filter(
                assigned_driver=profile,
                transport_status__in=[
                    TransportRequest.Status.DELIVERED,
                    TransportRequest.Status.COMPLETED,
                ],
            ).select_related("product", "buyer", "farmer")

            def delivery_row(t):
                return {
                    "id": t.id,
                    "product": t.product.name if t.product else "—",
                    "quantity_kg": t.quantity_kg,
                    "pickup_town": t.pickup_town,
                    "destination_town": t.destination_town,
                    "status": t.get_transport_status_display(),
                    "fee": str(t.proposed_transport_fee),
                    "pickup_date": t.preferred_pickup_date.isoformat() if t.preferred_pickup_date else "",
                    "contact": (t.farmer.get_full_name() or t.farmer.username) if t.farmer else "—",
                }

            def job_row(t):
                return {
                    "id": t.id,
                    "product": t.product.name if t.product else "—",
                    "quantity_kg": t.quantity_kg,
                    "estimated_weight_kg": t.estimated_weight_kg,
                    "pickup_location": t.pickup_location,
                    "pickup_town": t.pickup_town,
                    "destination": t.destination,
                    "destination_town": t.destination_town,
                    "fee": str(t.proposed_transport_fee),
                    "pickup_date": t.preferred_pickup_date.isoformat() if t.preferred_pickup_date else "",
                    "farmer_name": (t.farmer.get_full_name() or t.farmer.username) if t.farmer else "—",
                }

            return Response({
                "role": "driver",
                "has_profile": True,
                "display_name": user.get_full_name() or user.username,
                "verification_status": profile.verification_status,
                "county": profile.county,
                "town": profile.town,
                "areas_served": profile.areas_served,
                "license_class": profile.driving_license_class,
                "experience_years": profile.experience_years,
                "active_jobs": active.count(),
                "available_jobs": open_jobs.count(),
                "completed_jobs": completed.count(),
                "total_earnings": str(profile.total_earnings),
                "average_rating": str(profile.average_rating),
                "total_reviews": profile.reviews.count(),
                "vehicles": [
                    {
                        "id": v.id,
                        "name": f"{v.make_model} ({v.registration_number})",
                        "type": v.get_vehicle_type_display(),
                        "capacity_kg": v.max_capacity_kg,
                        "availability": v.get_availability_status_display(),
                        "insurance": v.insurance_status,
                        "inspected": v.inspection_status,
                    }
                    for v in profile.vehicles.all()
                ],
                "active_deliveries": [delivery_row(t) for t in active],
                "available_deliveries": [job_row(t) for t in open_jobs[:20]],
                "completed_deliveries": [delivery_row(t) for t in completed[:20]],
                "earnings": [
                    {
                        "id": e.id,
                        "amount": str(e.amount),
                        "status": e.get_payment_status_display(),
                        "reference": e.payment_reference,
                        "created_at": e.created_at.strftime("%d %b %Y"),
                    }
                    for e in profile.earnings.all()[:20]
                ],
                "reviews": [
                    {
                        "id": r.id,
                        "rating": r.rating,
                        "text": r.review_text,
                        "reviewer": r.reviewer.get_full_name() or r.reviewer.username,
                        "created_at": r.created_at.strftime("%d %b %Y"),
                    }
                    for r in profile.reviews.all()[:20]
                ],
            })

        return Response({
            "role": "buyer",
            "my_orders": Order.objects.filter(buyer=user).count(),
            "favorite_farmers": FavoriteFarm.objects.filter(buyer=user).count(),
            "unread_messages": Message.objects.filter(recipient=user, is_read=False).count(),
            "unread_notifications": PaymentNotification.objects.filter(recipient=user, is_read=False).count(),
        })

# ---------------------------------------------------------------------------
# Admin ViewSets
# ---------------------------------------------------------------------------
class AdminUserViewSet(viewsets.ModelViewSet):
    queryset = User.objects.all().order_by('-date_joined')
    serializer_class = UserSerializer
    permission_classes = [IsAdmin]
    filterset_fields = ["role", "is_verified"]
    search_fields = ["username", "email", "phone"]

    @action(detail=True, methods=["patch"])
    def verify(self, request, pk=None):
        user = self.get_object()
        user.is_verified = not user.is_verified
        user.save(update_fields=["is_verified"])
        return Response(self.get_serializer(user).data)


class AdminProductViewSet(viewsets.ModelViewSet):
    queryset = Product.objects.all().order_by('-created_at')
    serializer_class = ProductSerializer
    permission_classes = [IsAdmin]
    filterset_fields = ["status", "is_approved"]
    search_fields = ["name", "farmer__username", "category"]

    @action(detail=True, methods=["patch"])
    def toggle_approval(self, request, pk=None):
        product = self.get_object()
        product.is_approved = not product.is_approved
        product.save(update_fields=["is_approved"])
        return Response(self.get_serializer(product).data)


class AdminOrderViewSet(viewsets.ReadOnlyModelViewSet):
    queryset = Order.objects.select_related(
        "buyer", "product", "product__farmer", "approved_by"
    ).order_by("-created_at")
    serializer_class = OrderSerializer
    permission_classes = [IsAdmin]
    filterset_fields = ["status", "payment_status", "approval_status"]
    search_fields = ["buyer__username", "product__name", "product__farmer__username"]

    def get_queryset(self):
        qs = super().get_queryset()
        for param in ("status", "payment_status", "approval_status"):
            val = (self.request.query_params.get(param) or "").strip()
            if val:
                qs = qs.filter(**{param: val})
        return qs

    @action(detail=True, methods=["post"])
    def approve(self, request, pk=None):
        from .services import payments as payment_service

        order = self.get_object()
        note = (request.data.get("note") or request.data.get("reason") or "").strip()
        try:
            updated = payment_service.approve_paid_order(order, request.user, note=note)
        except payment_service.PaymentError as exc:
            return Response({"detail": str(exc)}, status=status.HTTP_400_BAD_REQUEST)
        return Response({
            "detail": f"Order #ORD-{updated.pk} approved and seller notified.",
            "order": OrderSerializer(updated, context={"request": request}).data,
        })

    @action(detail=True, methods=["post"])
    def reject(self, request, pk=None):
        from .services import payments as payment_service

        order = self.get_object()
        reason = (request.data.get("reason") or request.data.get("note") or "").strip()
        try:
            updated = payment_service.reject_paid_order(order, request.user, reason=reason)
        except payment_service.PaymentError as exc:
            return Response({"detail": str(exc)}, status=status.HTTP_400_BAD_REQUEST)
        return Response({
            "detail": f"Order #ORD-{updated.pk} rejected.",
            "order": OrderSerializer(updated, context={"request": request}).data,
        })

    @action(detail=False, methods=["get"], url_path="audit-trail")
    def audit_trail(self, request):
        entries = (
            OrderApprovalAudit.objects.select_related(
                "order", "order__buyer", "order__product", "administrator"
            )
            .order_by("-created_at")[:100]
        )
        return Response([
            {
                "id": entry.id,
                "order": entry.order_id,
                "order_reference": f"ORD-{entry.order_id}",
                "product_name": entry.order.product.name if entry.order and entry.order.product else "",
                "buyer_name": entry.order.buyer.username if entry.order and entry.order.buyer else "",
                "amount": str(entry.order.grand_total) if entry.order else "0",
                "administrator": entry.administrator.username if entry.administrator else "System",
                "decision": entry.decision,
                "note": entry.note,
                "created_at": entry.created_at.isoformat(),
            }
            for entry in entries
        ])


class AdminWeatherAlertViewSet(viewsets.ModelViewSet):
    queryset = WeatherAlert.objects.all().order_by('-starts_at')
    serializer_class = WeatherAlertSerializer
    permission_classes = [IsAdmin]


class AdminFarmingTipViewSet(viewsets.ModelViewSet):
    queryset = FarmingTip.objects.all().order_by('-created_at')
    serializer_class = FarmingTipSerializer
    permission_classes = [IsAdmin]

# ---------------------------------------------------------------------------
# Admin views behind the in-app admin dashboard (every one is IsAdmin)
# ---------------------------------------------------------------------------
class AdminDiseaseReportViewSet(viewsets.ReadOnlyModelViewSet):
    """GET /api/admin/disease-reports/ — every AI diagnosis across the platform."""
    queryset = DiseaseReport.objects.select_related("farmer").order_by("-created_at")
    serializer_class = DiseaseReportSerializer
    permission_classes = [IsAdmin]
    filterset_fields = ["predicted_label"]


class AdminMessageViewSet(viewsets.ReadOnlyModelViewSet):
    """GET /api/admin/messages/ — message moderation feed."""
    queryset = Message.objects.select_related("sender", "recipient").order_by("-created_at")
    serializer_class = MessageSerializer
    permission_classes = [IsAdmin]


class AdminExpertQuestionViewSet(viewsets.ModelViewSet):
    """GET/PATCH /api/admin/expert-questions/ — review and answer user questions."""
    queryset = ExpertQuestion.objects.select_related("asked_by").order_by("-created_at")
    serializer_class = ExpertQuestionSerializer
    permission_classes = [IsAdmin]
    filterset_fields = ["status"]

    @action(detail=True, methods=["patch"])
    def answer(self, request, pk=None):
        question = self.get_object()
        answer = (request.data.get("answer") or "").strip()
        if not answer:
            return Response({"detail": "An answer is required."}, status=status.HTTP_400_BAD_REQUEST)
        question.answer = answer
        question.status = ExpertQuestion.Status.ANSWERED
        question.answered_at = timezone.now()
        question.save(update_fields=["answer", "status", "answered_at"])
        return Response(self.get_serializer(question).data)


# ---------------------------------------------------------------------------
# Transport jobs — driver accepts / declines an open request
# ---------------------------------------------------------------------------
class TransportRequestViewSet(viewsets.GenericViewSet):
    """POST /api/transport/{id}/accept/ — assign the job to the calling driver
    POST /api/transport/{id}/decline/ — record the driver passing on it
    """
    queryset = TransportRequest.objects.all()
    permission_classes = [permissions.IsAuthenticated]
    serializer_class = TransportRequestSerializer

    def _driver_profile(self, request):
        if request.user.role != "driver":
            return None
        return getattr(request.user, "driver_profile", None)

    @action(detail=True, methods=["post"])
    def accept(self, request, pk=None):
        profile = self._driver_profile(request)
        if profile is None:
            return Response({"detail": "Only registered drivers can accept transport jobs."},
                            status=status.HTTP_403_FORBIDDEN)

        job = self.get_object()

        if job.assigned_driver_id and job.assigned_driver_id != profile.id:
            return Response({"detail": "This job has already been taken by another driver."},
                            status=status.HTTP_409_CONFLICT)
        if job.transport_status != TransportRequest.Status.PENDING:
            return Response({"detail": "This job is no longer open."},
                            status=status.HTTP_409_CONFLICT)

        # Driver must have an available vehicle that can carry the load.
        vehicle = profile.vehicles.filter(
            availability_status=Vehicle.AvailabilityStatus.AVAILABLE
        ).order_by("-max_capacity_kg").first()
        if vehicle is None:
            return Response({"detail": "Add an available vehicle to your profile before accepting jobs."},
                            status=status.HTTP_400_BAD_REQUEST)
        if vehicle.max_capacity_kg < job.estimated_weight_kg:
            return Response(
                {"detail": f"This load needs {job.estimated_weight_kg}kg but your largest available "
                           f"vehicle carries {vehicle.max_capacity_kg}kg."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        with transaction.atomic():
            job = TransportRequest.objects.select_for_update().get(pk=job.pk)
            if job.assigned_driver_id or job.transport_status != TransportRequest.Status.PENDING:
                return Response({"detail": "This job has already been taken."},
                                status=status.HTTP_409_CONFLICT)
            job.assigned_driver = profile
            job.transport_status = TransportRequest.Status.ACCEPTED
            job.save(update_fields=["assigned_driver", "transport_status", "updated_at"])

            TransportAssignment.objects.update_or_create(
                transport_request=job,
                driver=profile,
                defaults={
                    "vehicle": vehicle,
                    "assignment_status": TransportAssignment.AssignmentStatus.ACCEPTED,
                    "accepted_at": timezone.now(),
                },
            )
            DeliveryUpdate.objects.create(
                transport_request=job,
                update_type=DeliveryUpdate.UpdateType.ACCEPTED,
                notes=f"Accepted by {user_display(request.user)}",
            )

        return Response({"detail": "Job accepted.", "job": TransportRequestSerializer(job).data})

    @action(detail=True, methods=["post"])
    def decline(self, request, pk=None):
        profile = self._driver_profile(request)
        if profile is None:
            return Response({"detail": "Only registered drivers can decline transport jobs."},
                            status=status.HTTP_403_FORBIDDEN)

        job = self.get_object()
        if job.assigned_driver_id:
            return Response({"detail": "This job has already been taken."},
                            status=status.HTTP_409_CONFLICT)

        TransportAssignment.objects.update_or_create(
            transport_request=job,
            driver=profile,
            defaults={
                "assignment_status": TransportAssignment.AssignmentStatus.REJECTED,
                "rejected_at": timezone.now(),
                "rejection_reason": (request.data.get("reason") or "").strip(),
            },
        )
        return Response({"detail": "Job declined."})


def user_display(user):
    return user.get_full_name() or user.username

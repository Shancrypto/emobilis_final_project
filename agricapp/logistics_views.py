"""Driver Vehicles, Profile Management, Find a Driver, and Buyer Transport Requests.

Endpoints:
    GET        /api/drivers/                       — verified drivers & available vehicles (for buyers)
    GET/POST   /api/transport-requests/            — buyer/farmer delivery requests & tracking
    POST       /api/transport-requests/{id}/cancel/ — requester cancels pending request
    GET/POST   /api/driver/vehicles/               — driver's vehicles (list & add with photo)
    PATCH/DELETE /api/driver/vehicles/{id}/        — driver edits/deletes own vehicle
    GET/PATCH/POST /api/driver/profile/            — driver views/updates profile, availability & docs
"""
from __future__ import annotations

import re
from datetime import date, timedelta
from decimal import Decimal

from django.db import transaction
from django.db.models import Q
from django.utils import timezone
from rest_framework import mixins, permissions, serializers, status, viewsets
from rest_framework.decorators import action
from rest_framework.parsers import FormParser, JSONParser, MultiPartParser
from rest_framework.response import Response
from rest_framework.views import APIView

from .models import (
    DeliveryUpdate,
    DriverProfile,
    Order,
    PaymentNotification,
    Product,
    TransportRequest,
    User,
    Vehicle,
)


def _ensure_driver_profile(user: User) -> DriverProfile | None:
    if user.role != User.Role.DRIVER:
        return None
    return getattr(user, "driver_profile", None)


class VehicleSerializer(serializers.ModelSerializer):
    vehicle_type_display = serializers.CharField(source="get_vehicle_type_display", read_only=True)
    availability_display = serializers.CharField(source="get_availability_status_display", read_only=True)
    photo_url = serializers.SerializerMethodField()

    class Meta:
        model = Vehicle
        fields = [
            "id", "registration_number", "vehicle_type", "vehicle_type_display",
            "make_model", "year", "max_capacity_kg", "photo", "photo_url",
            "insurance_status", "insurance_expiry", "inspection_status",
            "availability_status", "availability_display", "created_at", "updated_at",
        ]
        read_only_fields = ["id", "created_at", "updated_at"]

    def get_photo_url(self, obj):
        if obj.photo:
            request = self.context.get("request")
            return request.build_absolute_uri(obj.photo.url) if request else obj.photo.url
        return None

    def validate_registration_number(self, value):
        cleaned = re.sub(r"\s+", " ", (value or "").strip().upper())
        if len(cleaned) < 4 or not re.fullmatch(r"[A-Z0-9 -]{4,20}", cleaned):
            raise serializers.ValidationError("Enter a valid registration number (e.g. KDA 123A).")
        qs = Vehicle.objects.filter(registration_number__iexact=cleaned)
        if self.instance:
            qs = qs.exclude(pk=self.instance.pk)
        if qs.exists():
            raise serializers.ValidationError("A vehicle with this registration number is already registered.")
        return cleaned

    def validate_year(self, value):
        current_year = date.today().year + 1
        if value < 1970 or value > current_year:
            raise serializers.ValidationError(f"Enter a valid manufacturing year between 1970 and {current_year}.")
        return value

    def validate_max_capacity_kg(self, value):
        if value < 10:
            raise serializers.ValidationError("Carrying capacity must be at least 10 kg.")
        return value


class DriverDirectorySerializer(serializers.ModelSerializer):
    full_name = serializers.SerializerMethodField()
    phone = serializers.CharField(source="user.phone", read_only=True)
    avatar_url = serializers.SerializerMethodField()
    vehicles = serializers.SerializerMethodField()

    class Meta:
        model = DriverProfile
        fields = [
            "id", "full_name", "phone", "avatar_url", "county", "town",
            "areas_served", "experience_years", "average_rating",
            "total_jobs_completed", "is_available", "verification_status", "vehicles",
        ]

    def get_full_name(self, obj):
        return obj.user.get_full_name() or obj.user.username

    def get_avatar_url(self, obj):
        if obj.user.avatar:
            request = self.context.get("request")
            return request.build_absolute_uri(obj.user.avatar.url) if request else obj.user.avatar.url
        return None

    def get_vehicles(self, obj):
        qs = obj.vehicles.filter(availability_status=Vehicle.AvailabilityStatus.AVAILABLE)
        return VehicleSerializer(qs, many=True, context=self.context).data


class DriverDirectoryViewSet(viewsets.ReadOnlyModelViewSet):
    """GET /api/drivers/ — list verified, available drivers and their vehicles."""

    serializer_class = DriverDirectorySerializer
    permission_classes = [permissions.IsAuthenticated]

    def get_queryset(self):
        qs = (
            DriverProfile.objects.filter(
                verification_status=DriverProfile.VerificationStatus.VERIFIED,
                is_available=True,
                user__is_active=True,
            )
            .select_related("user")
            .prefetch_related("vehicles")
            .order_by("-average_rating", "-total_jobs_completed")
        )
        location = (self.request.query_params.get("location") or "").strip()
        vehicle_type = (self.request.query_params.get("vehicle_type") or "").strip()
        if location:
            qs = qs.filter(
                Q(county__icontains=location)
                | Q(town__icontains=location)
                | Q(areas_served__icontains=location)
            )
        if vehicle_type:
            qs = qs.filter(
                vehicles__vehicle_type=vehicle_type,
                vehicles__availability_status=Vehicle.AvailabilityStatus.AVAILABLE,
            ).distinct()
        return qs


class DriverVehicleViewSet(viewsets.ModelViewSet):
    """CRUD for the logged-in driver's vehicles."""

    serializer_class = VehicleSerializer
    permission_classes = [permissions.IsAuthenticated]
    parser_classes = [MultiPartParser, FormParser, JSONParser]

    def get_queryset(self):
        profile = _ensure_driver_profile(self.request.user)
        if profile is None:
            return Vehicle.objects.none()
        return Vehicle.objects.filter(driver=profile).order_by("-created_at")

    def create(self, request, *args, **kwargs):
        profile = _ensure_driver_profile(request.user)
        if profile is None:
            return Response(
                {"detail": "Only driver accounts with a driver profile can add vehicles."},
                status=status.HTTP_403_FORBIDDEN,
            )
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        vehicle = serializer.save(driver=profile)
        return Response(self.get_serializer(vehicle).data, status=status.HTTP_201_CREATED)


class DriverProfileAPIView(APIView):
    """GET / PATCH / POST /api/driver/profile/ — driver updates personal info, availability, avatar & licence."""

    permission_classes = [permissions.IsAuthenticated]
    parser_classes = [MultiPartParser, FormParser, JSONParser]

    def _serialize(self, user: User, profile: DriverProfile, request):
        return {
            "id": profile.id,
            "full_name": user.get_full_name() or user.username,
            "first_name": user.first_name,
            "last_name": user.last_name,
            "email": user.email,
            "phone": user.phone,
            "location": user.location,
            "avatar_url": request.build_absolute_uri(user.avatar.url) if user.avatar else None,
            "county": profile.county,
            "town": profile.town,
            "areas_served": profile.areas_served,
            "driving_license_number": profile.driving_license_number,
            "driving_license_class": profile.driving_license_class,
            "driving_license_expiry": profile.driving_license_expiry,
            "experience_years": profile.experience_years,
            "emergency_contact": profile.emergency_contact,
            "emergency_contact_phone": profile.emergency_contact_phone,
            "verification_status": profile.verification_status,
            "is_available": profile.is_available,
            "average_rating": float(profile.average_rating),
            "total_jobs_completed": profile.total_jobs_completed,
            "driving_license_photo_url": (
                request.build_absolute_uri(profile.driving_license_photo.url)
                if profile.driving_license_photo else None
            ),
        }

    def get(self, request):
        profile = _ensure_driver_profile(request.user)
        if profile is None:
            return Response({"detail": "Driver profile not found."}, status=status.HTTP_404_NOT_FOUND)
        return Response(self._serialize(request.user, profile, request))

    def patch(self, request):
        profile = _ensure_driver_profile(request.user)
        if profile is None:
            return Response({"detail": "Driver profile not found."}, status=status.HTTP_404_NOT_FOUND)

        user = request.user
        data = request.data
        user_fields = []
        for field in ("first_name", "last_name", "phone", "location"):
            if field in data and data.get(field) is not None:
                setattr(user, field, str(data.get(field)).strip())
                user_fields.append(field)
        if "avatar" in request.FILES:
            user.avatar = request.FILES["avatar"]
            user_fields.append("avatar")
        if user_fields:
            user.save(update_fields=user_fields)

        profile_fields = []
        for field in (
            "county", "town", "areas_served", "driving_license_class",
            "emergency_contact", "emergency_contact_phone",
        ):
            if field in data and data.get(field) is not None:
                setattr(profile, field, str(data.get(field)).strip())
                profile_fields.append(field)

        if "experience_years" in data and str(data.get("experience_years")).strip() != "":
            try:
                profile.experience_years = max(0, int(data.get("experience_years")))
                profile_fields.append("experience_years")
            except (TypeError, ValueError):
                return Response({"detail": "Invalid experience_years."}, status=status.HTTP_400_BAD_REQUEST)

        if "is_available" in data:
            val = data.get("is_available")
            profile.is_available = val if isinstance(val, bool) else str(val).lower() in {"1", "true", "yes", "on"}
            profile_fields.append("is_available")

        if "driving_license_photo" in request.FILES:
            profile.driving_license_photo = request.FILES["driving_license_photo"]
            profile_fields.append("driving_license_photo")

        if profile_fields:
            profile_fields.append("updated_at")
            profile.save(update_fields=profile_fields)

        return Response(self._serialize(user, profile, request))

    def post(self, request):
        return self.patch(request)


class BuyerTransportSerializer(serializers.ModelSerializer):
    product_name = serializers.SerializerMethodField()
    driver_name = serializers.SerializerMethodField()
    driver_phone = serializers.SerializerMethodField()
    vehicle_label = serializers.SerializerMethodField()
    status_display = serializers.CharField(source="get_transport_status_display", read_only=True)
    updates = serializers.SerializerMethodField()

    class Meta:
        model = TransportRequest
        fields = [
            "id", "order", "product", "product_name", "cargo_description",
            "quantity_kg", "estimated_weight_kg", "pickup_location", "pickup_town",
            "destination", "destination_town", "preferred_pickup_date",
            "delivery_deadline", "special_instructions", "proposed_transport_fee",
            "transport_status", "status_display", "preferred_driver", "preferred_vehicle",
            "assigned_driver", "driver_name", "driver_phone", "vehicle_label",
            "updates", "created_at", "updated_at",
        ]
        read_only_fields = ["id", "transport_status", "assigned_driver", "created_at", "updated_at"]

    def get_product_name(self, obj):
        return obj.product.name if obj.product_id else (obj.cargo_description or "Agricultural Produce")

    def get_driver_name(self, obj):
        drv = obj.assigned_driver or obj.preferred_driver
        return (drv.user.get_full_name() or drv.user.username) if drv else None

    def get_driver_phone(self, obj):
        drv = obj.assigned_driver or obj.preferred_driver
        return drv.user.phone if drv else None

    def get_vehicle_label(self, obj):
        if obj.preferred_vehicle_id:
            return f"{obj.preferred_vehicle.make_model} ({obj.preferred_vehicle.registration_number})"
        return None

    def get_updates(self, obj):
        return [
            {
                "update_type": u.update_type,
                "notes": u.notes,
                "created_at": u.created_at.isoformat(),
            }
            for u in obj.delivery_updates.all()[:10]
        ]


class BuyerTransportViewSet(mixins.ListModelMixin, mixins.RetrieveModelMixin, viewsets.GenericViewSet):
    """GET / POST /api/transport-requests/ — buyers & farmers request and track deliveries."""

    serializer_class = BuyerTransportSerializer
    permission_classes = [permissions.IsAuthenticated]

    def get_queryset(self):
        user = self.request.user
        return (
            TransportRequest.objects.filter(
                Q(buyer=user) | Q(farmer=user) | Q(requester=user)
            )
            .select_related("product", "assigned_driver__user", "preferred_driver__user", "preferred_vehicle")
            .prefetch_related("delivery_updates")
            .distinct()
            .order_by("-created_at")
        )

    def create(self, request):
        if request.user.role not in {User.Role.BUYER, User.Role.FARMER, User.Role.ADMIN}:
            return Response(
                {"detail": "Only buyers or farmers can request transport."},
                status=status.HTTP_403_FORBIDDEN,
            )

        data = request.data
        order_id = data.get("order")
        product_id = data.get("product")
        order_obj = None
        product_obj = None
        farmer_obj = request.user if request.user.role == User.Role.FARMER else None
        buyer_obj = request.user if request.user.role == User.Role.BUYER else None

        if order_id:
            order_obj = Order.objects.select_related("product", "product__farmer", "buyer").filter(pk=order_id).first()
            if order_obj is None:
                return Response({"detail": "Selected order not found."}, status=status.HTTP_404_NOT_FOUND)
            if order_obj.buyer_id != request.user.id and order_obj.product.farmer_id != request.user.id:
                return Response({"detail": "You can only request transport for your own order."}, status=status.HTTP_403_FORBIDDEN)
            if hasattr(order_obj, "transport") and order_obj.transport is not None:
                return Response({"detail": "A transport request already exists for this order."}, status=status.HTTP_400_BAD_REQUEST)
            product_obj = order_obj.product
            farmer_obj = order_obj.product.farmer
            buyer_obj = order_obj.buyer
        elif product_id:
            product_obj = Product.objects.select_related("farmer").filter(pk=product_id).first()
            if product_obj:
                farmer_obj = product_obj.farmer

        pickup_location = (data.get("pickup_location") or (product_obj.location if product_obj else "") or "").strip()
        pickup_town = (data.get("pickup_town") or pickup_location).strip()
        destination = (data.get("destination") or (order_obj.delivery_address if order_obj else request.user.location) or "").strip()
        destination_town = (data.get("destination_town") or destination).strip()
        cargo = (data.get("cargo_description") or (product_obj.name if product_obj else "") or "Agricultural Produce").strip()

        if not pickup_location or not destination:
            return Response(
                {"detail": "Pickup location and destination are required."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        try:
            qty = int(data.get("quantity_kg") or (order_obj.quantity_kg if order_obj else 10))
            fee = Decimal(str(data.get("proposed_transport_fee") or (order_obj.delivery_fee if order_obj and order_obj.delivery_fee else 250)))
        except Exception:
            return Response({"detail": "Invalid quantity or transport fee."}, status=status.HTTP_400_BAD_REQUEST)

        if qty < 1 or fee < 1:
            return Response({"detail": "Quantity and delivery fee must be positive."}, status=status.HTTP_400_BAD_REQUEST)

        pref_driver = None
        if data.get("preferred_driver"):
            pref_driver = DriverProfile.objects.select_related("user").filter(
                pk=data.get("preferred_driver"),
                verification_status=DriverProfile.VerificationStatus.VERIFIED,
            ).first()
            if pref_driver is None:
                return Response({"detail": "Selected driver is not available."}, status=status.HTTP_400_BAD_REQUEST)

        pref_vehicle = None
        if data.get("preferred_vehicle"):
            pref_vehicle = Vehicle.objects.filter(pk=data.get("preferred_vehicle")).first()

        today = timezone.localdate()
        pickup_date = data.get("preferred_pickup_date") or today
        deadline = data.get("delivery_deadline") or (today + timedelta(days=2))

        with transaction.atomic():
            tr = TransportRequest.objects.create(
                farmer=farmer_obj,
                requester=request.user,
                order=order_obj,
                product=product_obj,
                cargo_description=cargo,
                buyer=buyer_obj,
                quantity_kg=qty,
                estimated_weight_kg=qty,
                pickup_location=pickup_location,
                pickup_town=pickup_town,
                destination=destination,
                destination_town=destination_town,
                preferred_pickup_date=pickup_date,
                delivery_deadline=deadline,
                special_instructions=(data.get("special_instructions") or "").strip(),
                proposed_transport_fee=fee,
                preferred_driver=pref_driver,
                preferred_vehicle=pref_vehicle,
            )

        # Notify preferred driver or all verified available drivers
        if pref_driver:
            PaymentNotification.objects.create(
                recipient=pref_driver.user,
                order=order_obj,
                notification_type="delivery_request",
                link_view="driverjobs",
                message=f"New delivery request from {request.user.username}: {pickup_town} → {destination_town} ({qty}kg, KSh {fee}).",
            )
        else:
            drivers = DriverProfile.objects.filter(
                verification_status=DriverProfile.VerificationStatus.VERIFIED,
                is_available=True,
            ).select_related("user")[:50]
            PaymentNotification.objects.bulk_create([
                PaymentNotification(
                    recipient=d.user,
                    order=order_obj,
                    notification_type="delivery_request",
                    link_view="driverjobs",
                    message=f"Open delivery request: {pickup_town} → {destination_town} ({qty}kg, KSh {fee}).",
                )
                for d in drivers
            ])

        return Response(self.get_serializer(tr).data, status=status.HTTP_201_CREATED)

    @action(detail=True, methods=["post"])
    def cancel(self, request, pk=None):
        tr = self.get_object()
        if tr.transport_status not in {TransportRequest.Status.PENDING, TransportRequest.Status.DRIVER_REQUESTED}:
            return Response(
                {"detail": "Only pending transport requests can be cancelled."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        tr.transport_status = TransportRequest.Status.CANCELLED
        tr.save(update_fields=["transport_status", "updated_at"])
        return Response(self.get_serializer(tr).data)

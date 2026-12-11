from django.contrib.auth import get_user_model
from rest_framework import serializers
import re

from .models import (
    BuyerProfile,
    DiseaseReport,
    ExpertQuestion,
    FarmerProfile,
    FarmingTip,
    FavoriteFarm,
    MarketPrice,
    Message,
    Order,
    Product,
    ProductImage,
    TransportRequest,
    WeatherAlert,
)

User = get_user_model()


class UserSerializer(serializers.ModelSerializer):
    class Meta:
        model = User
        fields = [
            "id", "username", "email", "role", "phone", "country", "location",
            "avatar", "is_verified", "verification_status", "is_active", "date_joined",
        ]
        read_only_fields = [
            "is_verified", "verification_status", "is_active", "date_joined",
        ]


def _generate_username(email):
    """Build a valid Django username from an email address."""
    base = email.split("@")[0]
    base = re.sub(r"[^\w.@+-]", "_", base)[:30] or "user"
    username = base
    counter = 1
    while User.objects.filter(username=username).exists():
        username = f"{base}{counter}"
        counter += 1
    return username


class RegisterSerializer(serializers.ModelSerializer):
    password = serializers.CharField(write_only=True, min_length=8)
    full_name = serializers.CharField(write_only=True, required=False, allow_blank=True)
    phone = serializers.CharField(required=True, max_length=20)
    country = serializers.CharField(required=True, max_length=80)
    # username is always auto-generated from the email — never required from the client
    username = serializers.CharField(read_only=True)

    class Meta:
        model = User
        fields = ["id", "username", "email", "password", "role", "phone", "country", "location", "full_name"]

    def validate_email(self, value):
        email = value.strip().lower()
        if User.objects.filter(email=email).exists():
            raise serializers.ValidationError("An account with this email already exists.")
        return email

    def validate_phone(self, value):
        if not value.strip():
            raise serializers.ValidationError("Phone number is required.")
        return value.strip()

    def validate_country(self, value):
        if not value.strip():
            raise serializers.ValidationError("Country is required.")
        return value.strip()

    def create(self, validated_data):
        validated_data.pop("full_name", None)
        password = validated_data.pop("password")
        email = validated_data["email"].lower()
        validated_data["email"] = email
        validated_data["username"] = _generate_username(email)
        user = User(**validated_data)
        user.set_password(password)
        user.save()
        if user.role == User.Role.FARMER:
            FarmerProfile.objects.get_or_create(user=user)
        return user


class FarmerProfileSerializer(serializers.ModelSerializer):
    class Meta:
        model = FarmerProfile
        fields = [
            "id", "farm_name", "bio", "years_farming", "national_id", "county",
            "sub_county", "farm_location", "agricultural_activities", "products_intended",
            "national_id_document", "farm_photo", "cooperative_membership", "additional_evidence"
        ]


class BuyerProfileSerializer(serializers.ModelSerializer):
    class Meta:
        model = BuyerProfile
        fields = [
            "id", "county", "delivery_location", "buyer_category",
            "business_registration_document"
        ]


class ProductSerializer(serializers.ModelSerializer):
    farmer_name = serializers.CharField(source="farmer.username", read_only=True)
    farmer_verified = serializers.BooleanField(source="farmer.is_verified", read_only=True)
    library_image = serializers.PrimaryKeyRelatedField(
        queryset=ProductImage.objects.filter(is_active=True),
        write_only=True, required=False,
        help_text="ID of a ProductImage library entry to copy onto this product.",
    )

    class Meta:
        model = Product
        fields = [
            "id", "farmer", "farmer_name", "farmer_verified", "name", "category", "description",
            "price_per_kg", "quantity_kg", "location", "image", "library_image", "status", "is_approved",
            "created_at", "updated_at",
        ]
        read_only_fields = ["farmer", "is_approved", "created_at", "updated_at"]

    def create(self, validated_data):
        library_image = validated_data.pop("library_image", None)
        product = Product(**validated_data)
        product.farmer = self.context["request"].user
        if library_image and not product.image:
            # Copy the library file so the product owns its image permanently —
            # deleting a library entry later can never break this listing.
            from django.core.files import File
            library_image.image.open("rb")
            try:
                product.image.save(
                    f"lib_{library_image.pk}_{library_image.image.name.split('/')[-1]}",
                    File(library_image.image),
                    save=False,
                )
            finally:
                library_image.image.close()
        product.save()
        return product

    def update(self, instance, validated_data):
        library_image = validated_data.pop("library_image", None)
        if library_image and not validated_data.get("image"):
            from django.core.files import File
            library_image.image.open("rb")
            try:
                instance.image.save(
                    f"lib_{library_image.pk}_{library_image.image.name.split('/')[-1]}",
                    File(library_image.image),
                    save=False,
                )
            finally:
                library_image.image.close()
        return super().update(instance, validated_data)


class ProductImageSerializer(serializers.ModelSerializer):
    image_url = serializers.SerializerMethodField()

    class Meta:
        model = ProductImage
        fields = [
            "id", "title", "category", "keywords", "image_url",
            "source", "license_note", "attribution", "created_at",
        ]
        read_only_fields = fields

    def get_image_url(self, obj):
        try:
            return obj.image.url
        except (ValueError, AttributeError):
            return ""


class OrderSerializer(serializers.ModelSerializer):
    order_reference = serializers.SerializerMethodField()
    product_name = serializers.CharField(source="product.name", read_only=True)
    product_image = serializers.SerializerMethodField()
    unit_price = serializers.DecimalField(source="product.price_per_kg", max_digits=8, decimal_places=2, read_only=True)
    farmer_name = serializers.CharField(source="product.farmer.username", read_only=True)
    buyer_name = serializers.CharField(source="buyer.username", read_only=True)
    approved_by_name = serializers.CharField(source="approved_by.username", read_only=True, default=None)
    grand_total = serializers.DecimalField(max_digits=10, decimal_places=2, read_only=True)
    mpesa_receipt = serializers.SerializerMethodField()

    class Meta:
        model = Order
        fields = [
            "id", "order_reference", "buyer", "buyer_name", "product", "product_name", "product_image",
            "unit_price", "farmer_name", "quantity_kg", "total_price", "delivery_fee", "grand_total",
            "delivery_address", "status", "payment_status", "approval_status",
            "paid_at", "approved_at", "approved_by_name", "rejection_reason", "mpesa_receipt",
            "created_at", "updated_at",
        ]
        read_only_fields = [
            "buyer", "total_price", "delivery_fee", "status", "payment_status",
            "approval_status", "paid_at", "approved_at", "approved_by_name",
            "rejection_reason", "created_at", "updated_at",
        ]

    def get_order_reference(self, obj):
        return f"ORD-{obj.pk}"

    def get_mpesa_receipt(self, obj):
        pay = obj.payments.filter(status="success").order_by("-completed_at").first()
        if not pay:
            pay = obj.group_payments.filter(status="success").order_by("-completed_at").first()
        return pay.mpesa_receipt if pay else None

    def get_product_image(self, obj):
        image = getattr(obj.product, "image", None)
        if not image:
            return None
        request = self.context.get("request")
        url = image.url
        return request.build_absolute_uri(url) if request else url

    def validate(self, attrs):
        product = attrs["product"]
        qty = attrs["quantity_kg"]
        if not product.is_approved or product.status == Product.Status.REMOVED:
            raise serializers.ValidationError("This product is not available for purchase.")
        if qty > product.quantity_kg:
            raise serializers.ValidationError(
                f"Only {product.quantity_kg}kg of {product.name} is available."
            )
        return attrs

    def create(self, validated_data):
        from django.conf import settings as django_settings
        from django.db import transaction

        validated_data["buyer"] = self.context["request"].user
        with transaction.atomic():
            product = Product.objects.select_for_update().get(pk=validated_data["product"].pk)
            qty = validated_data["quantity_kg"]
            if qty > product.quantity_kg:
                raise serializers.ValidationError(
                    f"Only {product.quantity_kg}kg of {product.name} is available."
                )
            validated_data["total_price"] = product.price_per_kg * qty
            validated_data["delivery_fee"] = django_settings.DELIVERY_FEE_KSH
            order = super().create(validated_data)
            product.quantity_kg -= order.quantity_kg
            if product.quantity_kg == 0:
                product.status = Product.Status.SOLD_OUT
            elif product.quantity_kg < 10:
                product.status = Product.Status.LOW_STOCK
            product.save(update_fields=["quantity_kg", "status"])
        return order


class OrderStatusUpdateSerializer(serializers.ModelSerializer):
    """Farmer-side workflow. The seller may ONLY advance delivery state AFTER payment AND admin approval."""

    ALLOWED_TRANSITIONS = {
        Order.Status.APPROVED: {Order.Status.IN_TRANSIT, Order.Status.CANCELLED},
        Order.Status.PAID: {Order.Status.IN_TRANSIT, Order.Status.CANCELLED},
        Order.Status.IN_TRANSIT: {Order.Status.DELIVERED},
        Order.Status.DELIVERED: set(),
        Order.Status.CANCELLED: set(),
        Order.Status.PENDING: set(),
        Order.Status.PENDING_ADMIN_APPROVAL: set(),
        Order.Status.REJECTED: set(),
    }

    class Meta:
        model = Order
        fields = ["status"]

    def validate_status(self, value):
        order = self.instance
        if value in {
            Order.Status.PAID,
            Order.Status.APPROVED,
            Order.Status.REJECTED,
            Order.Status.PENDING_ADMIN_APPROVAL,
        }:
            raise serializers.ValidationError(
                "Payment and approval statuses are controlled automatically and by administrators only."
            )
        if order.payment_status != Order.PaymentStatus.PAID:
            raise serializers.ValidationError(
                "This order has not been paid yet and cannot be processed."
            )
        if order.approval_status != Order.ApprovalStatus.APPROVED:
            raise serializers.ValidationError(
                "This order is awaiting administrator approval before the seller can process it."
            )
        allowed = self.ALLOWED_TRANSITIONS.get(order.status, set())
        if value not in allowed and value != order.status:
            readable = dict(Order.Status.choices)
            raise serializers.ValidationError(
                f"Cannot move an order from '{readable.get(order.status)}' to "
                f"'{readable.get(value)}'."
            )
        return value


class FavoriteFarmSerializer(serializers.ModelSerializer):
    farmer_name = serializers.CharField(source="farmer.username", read_only=True)
    farmer_location = serializers.CharField(source="farmer.location", read_only=True)
    farmer_verified = serializers.BooleanField(source="farmer.is_verified", read_only=True)

    class Meta:
        model = FavoriteFarm
        fields = ["id", "farmer", "farmer_name", "farmer_location", "farmer_verified", "created_at"]
        read_only_fields = ["created_at"]

    def create(self, validated_data):
        validated_data["buyer"] = self.context["request"].user
        return super().create(validated_data)


class MessageSerializer(serializers.ModelSerializer):
    sender_name = serializers.SerializerMethodField()
    recipient_name = serializers.SerializerMethodField()
    sender_role = serializers.CharField(source="sender.role", read_only=True)
    recipient_role = serializers.CharField(source="recipient.role", read_only=True)
    sender_avatar = serializers.SerializerMethodField()
    recipient_avatar = serializers.SerializerMethodField()
    product_name = serializers.CharField(source="product.name", read_only=True, default=None)
    job_title = serializers.CharField(source="job.title", read_only=True, default=None)

    class Meta:
        model = Message
        fields = [
            "id", "sender", "sender_name", "sender_role", "sender_avatar",
            "recipient", "recipient_name", "recipient_role", "recipient_avatar",
            "product", "product_name", "order", "transport_request", "job", "job_title",
            "parent", "body", "is_read", "created_at",
        ]
        read_only_fields = ["sender", "created_at"]

    def get_sender_name(self, obj):
        return obj.sender.get_full_name() or obj.sender.username

    def get_recipient_name(self, obj):
        return obj.recipient.get_full_name() or obj.recipient.username

    def _avatar(self, user):
        if user and user.avatar:
            request = self.context.get("request")
            return request.build_absolute_uri(user.avatar.url) if request else user.avatar.url
        return None

    def get_sender_avatar(self, obj):
        return self._avatar(obj.sender)

    def get_recipient_avatar(self, obj):
        return self._avatar(obj.recipient)

    def validate_recipient(self, recipient):
        me = self.context["request"].user
        if recipient == me:
            raise serializers.ValidationError("You cannot message yourself.")
        return recipient

    def create(self, validated_data):
        validated_data["sender"] = self.context["request"].user
        return super().create(validated_data)


class FarmingTipSerializer(serializers.ModelSerializer):
    class Meta:
        model = FarmingTip
        fields = ["id", "title", "body", "icon", "region", "created_at"]


class WeatherAlertSerializer(serializers.ModelSerializer):
    class Meta:
        model = WeatherAlert
        fields = ["id", "region", "headline", "detail", "severity", "starts_at", "ends_at"]


class MarketPriceSerializer(serializers.ModelSerializer):
    class Meta:
        model = MarketPrice
        fields = ["id", "crop_name", "region", "price_per_kg", "recorded_at"]


class DiseaseReportSerializer(serializers.ModelSerializer):
    class Meta:
        model = DiseaseReport
        fields = [
            "id", "farmer", "image", "predicted_label", "confidence",
            "recommendation", "created_at",
        ]
        read_only_fields = ["farmer", "predicted_label", "confidence", "recommendation", "created_at"]

    def create(self, validated_data):
        validated_data["farmer"] = self.context["request"].user
        return super().create(validated_data)


class ExpertQuestionSerializer(serializers.ModelSerializer):
    asked_by_name = serializers.CharField(source="asked_by.username", read_only=True)
    asked_by_email = serializers.CharField(source="asked_by.email", read_only=True)

    class Meta:
        model = ExpertQuestion
        fields = [
            "id", "asked_by", "asked_by_name", "asked_by_email", "question", "answer",
            "answered_by", "status", "created_at", "answered_at",
        ]
        read_only_fields = ["asked_by", "answer", "answered_by", "status", "created_at", "answered_at"]

    def create(self, validated_data):
        validated_data["asked_by"] = self.context["request"].user
        return super().create(validated_data)


class SalesAnalyticsSerializer(serializers.Serializer):
    """Not model-backed — shapes the aggregated response for the
    Sales Analytics chart (income per month + top crop)."""

    month = serializers.CharField()
    income = serializers.DecimalField(max_digits=10, decimal_places=2)


class TransportRequestSerializer(serializers.ModelSerializer):
    """Read shape for the driver job board and accept/decline responses."""
    product_name = serializers.CharField(source="product.name", read_only=True)
    farmer_name = serializers.CharField(source="farmer.username", read_only=True)

    class Meta:
        model = TransportRequest
        fields = [
            "id", "product", "product_name", "farmer", "farmer_name", "buyer",
            "quantity_kg", "estimated_weight_kg",
            "pickup_location", "pickup_town", "destination", "destination_town",
            "preferred_pickup_date", "delivery_deadline",
            "proposed_transport_fee", "transport_status", "assigned_driver",
            "created_at", "updated_at",
        ]
        read_only_fields = [
            "transport_status", "assigned_driver", "created_at", "updated_at",
        ]

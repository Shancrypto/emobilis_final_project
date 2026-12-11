from django.contrib import admin
# Register your models here.
from django.contrib import admin
from django.contrib.auth.admin import UserAdmin

admin.site.site_header = "Smart Agric Administration"
admin.site.site_title = "Smart Agric Admin Portal"
admin.site.index_title = "Smart Agric - Agricultural Marketplace & Logistics Management"

from .models import (
    BuyerProfile,
    User,
    FarmerProfile,
    Product,
    ProductImage,
    Order,
    OrderApprovalAudit,
    Payment,
    PaymentNotification,
    FavoriteFarm,
    Message,
    FarmingTip,
    WeatherAlert,
    MarketPrice,
    DiseaseReport,
    ExpertQuestion,
    PasswordResetCode,
    DriverProfile,
    Vehicle,
    TransportRequest,
    TransportAssignment,
    DeliveryUpdate,
    DriverReview,
    DriverEarning,
    JobPosting,
    JobApplication,
)


@admin.register(User)
class CustomUserAdmin(UserAdmin):
    list_display = (
        "username",
        "email",
        "role",
        "phone",
        "country",
        "location",
        "verification_status",
        "is_verified",
        "is_staff",
        "is_active",
    )

    list_filter = (
        "role",
        "verification_status",
        "is_verified",
        "is_staff",
        "is_active",
    )

    search_fields = (
        "username",
        "email",
        "phone",
        "location",
    )

    fieldsets = UserAdmin.fieldsets + (
        (
            "Agricultural Information",
            {
                "fields": (
                    "role",
                    "phone",
                    "country",
                    "location",
                    "avatar",
                    "is_verified",
                )
            },
        ),
        (
            "Verification",
            {
                "fields": (
                    "verification_status",
                    "verification_rejection_reason",
                    "verified_at",
                    "verified_by",
                )
            },
        ),
    )


@admin.register(FarmerProfile)
class FarmerProfileAdmin(admin.ModelAdmin):
    list_display = ("farm_name", "user", "county", "years_farming")
    search_fields = ("farm_name", "user__username", "county")


@admin.register(BuyerProfile)
class BuyerProfileAdmin(admin.ModelAdmin):
    list_display = ("user", "county", "buyer_category")
    list_filter = ("buyer_category", "county")
    search_fields = ("user__username", "county")


@admin.register(Product)
class ProductAdmin(admin.ModelAdmin):
    list_display = (
        "name",
        "farmer",
        "category",
        "price_per_kg",
        "quantity_kg",
        "unit_of_measurement",
        "location",
        "status",
        "is_approved",
        "created_at",
    )
    list_filter = ("status", "is_approved", "category", "unit_of_measurement")
    search_fields = ("name", "farmer__username", "category", "location")


@admin.register(ProductImage)
class ProductImageAdmin(admin.ModelAdmin):
    list_display = ("title", "category", "is_active", "source", "created_at")
    list_filter = ("category", "is_active")
    search_fields = ("title", "keywords", "source", "attribution")


@admin.register(Order)
class OrderAdmin(admin.ModelAdmin):
    list_display = (
        "id",
        "buyer",
        "product",
        "quantity_kg",
        "total_price",
        "delivery_fee",
        "payment_status",
        "approval_status",
        "status",
        "created_at",
    )
    list_filter = ("status", "payment_status", "approval_status")
    search_fields = ("buyer__username", "product__name")


@admin.register(Payment)
class PaymentAdmin(admin.ModelAdmin):
    list_display = (
        "id",
        "order_reference",
        "buyer",
        "phone_number",
        "amount",
        "status",
        "mpesa_receipt",
        "checkout_request_id",
        "transaction_date",
        "created_at",
    )
    list_filter = ("status", "method", "created_at")
    search_fields = ("order_reference", "mpesa_receipt", "phone_number", "checkout_request_id", "merchant_request_id")
    readonly_fields = ("callback_token", "raw_callback", "verification_response", "created_at", "updated_at", "completed_at")


@admin.register(OrderApprovalAudit)
class OrderApprovalAuditAdmin(admin.ModelAdmin):
    list_display = ("order", "decision", "administrator", "created_at")
    list_filter = ("decision", "created_at")
    search_fields = ("order__id", "administrator__username", "note")


@admin.register(PaymentNotification)
class PaymentNotificationAdmin(admin.ModelAdmin):
    list_display = ("recipient", "order", "notification_type", "is_read", "created_at")
    list_filter = ("notification_type", "is_read", "created_at")


@admin.register(FavoriteFarm)
class FavoriteFarmAdmin(admin.ModelAdmin):
    list_display = ("buyer", "farmer", "created_at")
    search_fields = ("buyer__username", "farmer__username")


@admin.register(Message)
class MessageAdmin(admin.ModelAdmin):
    list_display = (
        "sender",
        "recipient",
        "product",
        "is_read",
        "created_at",
    )
    list_filter = ("is_read",)
    search_fields = (
        "sender__username",
        "recipient__username",
        "body",
    )


@admin.register(FarmingTip)
class FarmingTipAdmin(admin.ModelAdmin):
    list_display = ("title", "region", "is_active", "created_at")
    list_filter = ("is_active", "region")
    search_fields = ("title", "body", "region")


@admin.register(WeatherAlert)
class WeatherAlertAdmin(admin.ModelAdmin):
    list_display = (
        "region",
        "headline",
        "severity",
        "starts_at",
        "ends_at",
    )
    list_filter = ("severity", "region")
    search_fields = ("region", "headline")


@admin.register(MarketPrice)
class MarketPriceAdmin(admin.ModelAdmin):
    list_display = (
        "crop_name",
        "region",
        "price_per_kg",
        "recorded_at",
    )
    list_filter = ("region", "crop_name")
    search_fields = ("crop_name", "region")


@admin.register(DiseaseReport)
class DiseaseReportAdmin(admin.ModelAdmin):
    list_display = (
        "id",
        "farmer",
        "predicted_label",
        "confidence",
        "created_at",
    )
    search_fields = (
        "farmer__username",
        "predicted_label",
    )


@admin.register(ExpertQuestion)
class ExpertQuestionAdmin(admin.ModelAdmin):
    list_display = (
        "id",
        "asked_by",
        "question",
        "status",
        "answered_by",
        "created_at",
    )
    list_filter = ("status",)
    search_fields = (
        "asked_by__username",
        "asked_by__email",
        "question",
        "answer",
    )


@admin.register(PasswordResetCode)
class PasswordResetCodeAdmin(admin.ModelAdmin):
    list_display = ("user", "code", "is_used", "created_at")
    list_filter = ("is_used",)


@admin.register(DriverProfile)
class DriverProfileAdmin(admin.ModelAdmin):
    list_display = (
        "user",
        "verification_status",
        "average_rating",
        "total_jobs_completed",
        "total_earnings",
        "created_at",
    )
    list_filter = ("verification_status", "created_at")
    search_fields = ("user__username", "user__email", "national_id", "driving_license_number")
    readonly_fields = ("average_rating", "total_jobs_completed", "total_earnings", "verified_at")
    fieldsets = (
        ("User", {"fields": ("user",)}),
        (
            "Identification",
            {
                "fields": (
                    "national_id",
                    "driving_license_number",
                    "driving_license_class",
                    "driving_license_expiry",
                )
            },
        ),
        (
            "Verification Documents",
            {
                "fields": (
                    "national_id_document",
                    "driving_license_photo",
                    "vehicle_logbook",
                    "insurance_document",
                )
            },
        ),
        (
            "Experience & Location",
            {
                "fields": (
                    "experience_years",
                    "county",
                    "town",
                    "areas_served",
                )
            },
        ),
        (
            "Emergency Contact",
            {
                "fields": (
                    "emergency_contact",
                    "emergency_contact_phone",
                )
            },
        ),
        (
            "Verification",
            {
                "fields": (
                    "verification_status",
                    "verified_at",
                    "verified_by",
                    "rejection_reason",
                )
            },
        ),
        (
            "Statistics",
            {
                "fields": (
                    "average_rating",
                    "total_jobs_completed",
                    "total_earnings",
                )
            },
        ),
    )


@admin.register(Vehicle)
class VehicleAdmin(admin.ModelAdmin):
    list_display = (
        "registration_number",
        "driver",
        "vehicle_type",
        "make_model",
        "max_capacity_kg",
        "availability_status",
        "created_at",
    )
    list_filter = ("vehicle_type", "availability_status", "inspection_status", "insurance_status")
    search_fields = ("registration_number", "driver__user__username", "make_model")


@admin.register(TransportRequest)
class TransportRequestAdmin(admin.ModelAdmin):
    list_display = (
        "id",
        "farmer",
        "product",
        "assigned_driver",
        "transport_status",
        "proposed_transport_fee",
        "created_at",
    )
    list_filter = ("transport_status", "created_at")
    search_fields = (
        "farmer__username",
        "product__name",
        "assigned_driver__user__username",
    )
    readonly_fields = ("created_at", "updated_at")


@admin.register(TransportAssignment)
class TransportAssignmentAdmin(admin.ModelAdmin):
    list_display = (
        "id",
        "driver",
        "transport_request",
        "assignment_status",
        "requested_at",
    )
    list_filter = ("assignment_status", "requested_at")
    search_fields = ("driver__user__username", "transport_request__id")


@admin.register(DeliveryUpdate)
class DeliveryUpdateAdmin(admin.ModelAdmin):
    list_display = (
        "transport_request",
        "update_type",
        "created_at",
    )
    list_filter = ("update_type", "created_at")
    search_fields = ("transport_request__id",)


@admin.register(DriverReview)
class DriverReviewAdmin(admin.ModelAdmin):
    list_display = (
        "driver",
        "reviewer",
        "rating",
        "created_at",
    )
    list_filter = ("rating", "created_at")
    search_fields = ("driver__user__username", "reviewer__username")


@admin.register(DriverEarning)
class DriverEarningAdmin(admin.ModelAdmin):
    list_display = (
        "driver",
        "transport_request",
        "amount",
        "payment_status",
        "created_at",
    )
    list_filter = ("payment_status", "created_at")
    search_fields = ("driver__user__username", "payment_reference")
    readonly_fields = ("created_at",)


@admin.register(JobPosting)
class JobPostingAdmin(admin.ModelAdmin):
    list_display = ("title", "employer", "employer_type", "category", "location", "employment_type", "payment_amount", "status", "created_at")
    list_filter = ("status", "category", "employment_type", "employer_type")
    search_fields = ("title", "location", "employer__username")


@admin.register(JobApplication)
class JobApplicationAdmin(admin.ModelAdmin):
    list_display = ("job", "applicant_name", "phone", "status", "created_at")
    list_filter = ("status", "created_at")
    search_fields = ("applicant_name", "phone", "job__title")
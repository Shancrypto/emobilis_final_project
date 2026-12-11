from django.contrib.auth.models import AbstractUser
from django.core.validators import MinValueValidator
from django.db import models
import uuid


class User(AbstractUser):
    """Extends Django's built-in user with a Smart Agricultural role.

    A single account can act as a buyer, a farmer, a driver, or both — the frontend's
    role toggle just changes which dashboard it shows for this user.
    """

    class Role(models.TextChoices):
        FARMER = "farmer", "Farmer"
        BUYER = "buyer", "Buyer"
        DRIVER = "driver", "Driver"
        ADMIN = "admin", "Admin"

    class VerificationStatus(models.TextChoices):
        PENDING = "pending", "Pending"
        UNDER_REVIEW = "under_review", "Under Review"
        APPROVED = "approved", "Approved"
        REJECTED = "rejected", "Rejected"

    role = models.CharField(max_length=10, choices=Role.choices, default=Role.BUYER)
    phone = models.CharField(max_length=20, blank=True)
    country = models.CharField(max_length=80, blank=True, help_text="Country of origin, e.g. Kenya")
    location = models.CharField(max_length=120, blank=True, help_text="Region/county, e.g. Uttar Pradesh")
    avatar = models.ImageField(upload_to="avatars/", blank=True, null=True)
    is_verified = models.BooleanField(default=False, help_text="Verified farmer/buyer badge")
    verification_status = models.CharField(
        max_length=15, choices=VerificationStatus.choices, default=VerificationStatus.PENDING
    )
    verification_rejection_reason = models.TextField(blank=True, help_text="Reason for verification rejection")
    verified_at = models.DateTimeField(null=True, blank=True)
    verified_by = models.ForeignKey(
        "self", on_delete=models.SET_NULL, null=True, blank=True, related_name="users_verified"
    )

    def __str__(self):
        return f"{self.username} ({self.role})"


class FarmerProfile(models.Model):
    """Extra farm-specific info, kept separate so User stays lean."""

    user = models.OneToOneField(User, on_delete=models.CASCADE, related_name="farmer_profile")
    farm_name = models.CharField(max_length=150, blank=True)
    bio = models.TextField(blank=True)
    years_farming = models.PositiveIntegerField(default=0)
    national_id = models.CharField(max_length=20, blank=True, help_text="National ID number")
    county = models.CharField(max_length=120, blank=True, help_text="County in Kenya")
    sub_county = models.CharField(max_length=120, blank=True, help_text="Sub-county")
    farm_location = models.TextField(blank=True, help_text="Detailed farm location")
    agricultural_activities = models.CharField(max_length=200, blank=True, help_text="Type of agricultural activities")
    products_intended = models.TextField(blank=True, help_text="Products intended to sell")
    national_id_document = models.ImageField(upload_to="verification_docs/national_id/", blank=True, null=True)
    farm_photo = models.ImageField(upload_to="verification_docs/farm_photos/", blank=True, null=True)
    cooperative_membership = models.ImageField(upload_to="verification_docs/cooperative/", blank=True, null=True)
    additional_evidence = models.ImageField(upload_to="verification_docs/additional/", blank=True, null=True)

    def __str__(self):
        return self.farm_name or self.user.username


class BuyerProfile(models.Model):
    """Extra buyer-specific information."""

    class BuyerCategory(models.TextChoices):
        INDIVIDUAL = "individual", "Individual"
        RETAILER = "retailer", "Retailer"
        WHOLESALER = "wholesaler", "Wholesaler"
        RESTAURANT = "restaurant", "Restaurant"
        INSTITUTION = "institution", "Institution"
        OTHER = "other", "Other"

    user = models.OneToOneField(User, on_delete=models.CASCADE, related_name="buyer_profile")
    county = models.CharField(max_length=120, blank=True, help_text="County in Kenya")
    delivery_location = models.TextField(blank=True, help_text="Default delivery location")
    buyer_category = models.CharField(
        max_length=20, choices=BuyerCategory.choices, default=BuyerCategory.INDIVIDUAL
    )
    business_registration_document = models.ImageField(
        upload_to="verification_docs/business_registration/", blank=True, null=True
    )

    def __str__(self):
        return f"{self.user.username} (Buyer)"


class Product(models.Model):
    """A produce listing created by a farmer — powers Featured Listings,
    Marketplace search, and My Products."""

    class Status(models.TextChoices):
        ACTIVE = "active", "Active"
        LOW_STOCK = "low_stock", "Low Stock"
        SOLD_OUT = "sold_out", "Sold Out"
        INACTIVE = "inactive", "Inactive"
        REMOVED = "removed", "Removed"  # soft-delete via admin moderation

    farmer = models.ForeignKey(User, on_delete=models.CASCADE, related_name="products",
                                limit_choices_to={"role": User.Role.FARMER})
    name = models.CharField(max_length=120)
    category = models.CharField(max_length=60, blank=True, help_text="e.g. Vegetables, Grains, Fruits")
    description = models.TextField(blank=True)
    price_per_kg = models.DecimalField(max_digits=8, decimal_places=2, validators=[MinValueValidator(0)])
    quantity_kg = models.PositiveIntegerField(default=0)
    unit_of_measurement = models.CharField(
        max_length=20, default="kg",
        help_text="Unit of measurement (kg, bags, crates, tonnes, etc.)"
    )
    location = models.CharField(max_length=120)
    harvest_date = models.DateField(null=True, blank=True, help_text="Date of harvest where applicable")
    image = models.ImageField(upload_to="products/", blank=True, null=True)
    status = models.CharField(max_length=12, choices=Status.choices, default=Status.ACTIVE)
    is_approved = models.BooleanField(default=True, help_text="Admin moderation flag")
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return f"{self.name} — {self.farmer.username}"


class Order(models.Model):
    """A buyer's order for a product — powers My Orders, Incoming Orders,
    and the Sales Analytics income chart.

    `status` is the *delivery/workflow* state only. Money is tracked by the
    independent `payment_status` (set by the payment provider callback, never
    by the seller) and `approval_status` (farmer/admin approval). Keeping the
    three separate is what stops a seller from faking revenue.
    """

    class Status(models.TextChoices):
        PENDING = "pending", "Pending Payment"
        PENDING_ADMIN_APPROVAL = "pending_admin_approval", "Pending Admin Approval"
        APPROVED = "approved", "Approved"
        REJECTED = "rejected", "Rejected"
        PAID = "paid", "Paid"
        IN_TRANSIT = "in_transit", "In Transit"
        DELIVERED = "delivered", "Delivered"
        CANCELLED = "cancelled", "Cancelled"

    class PaymentStatus(models.TextChoices):
        UNPAID = "unpaid", "Unpaid"
        PENDING = "pending", "Awaiting Payment"
        PAID = "paid", "Paid"
        REFUNDED = "refunded", "Refunded"
        FAILED = "failed", "Failed"

    class ApprovalStatus(models.TextChoices):
        PENDING = "pending", "Pending Admin Approval"
        APPROVED = "approved", "Approved"
        REJECTED = "rejected", "Rejected"

    buyer = models.ForeignKey(User, on_delete=models.CASCADE, related_name="orders_placed",
                               limit_choices_to={"role": User.Role.BUYER})
    product = models.ForeignKey(Product, on_delete=models.PROTECT, related_name="orders")
    quantity_kg = models.PositiveIntegerField(validators=[MinValueValidator(1)])
    total_price = models.DecimalField(max_digits=10, decimal_places=2)
    status = models.CharField(max_length=25, choices=Status.choices, default=Status.PENDING)

    # --- money / workflow (all additive, all defaulted) ---
    payment_status = models.CharField(
        max_length=10, choices=PaymentStatus.choices, default=PaymentStatus.UNPAID
    )
    approval_status = models.CharField(
        max_length=10, choices=ApprovalStatus.choices, default=ApprovalStatus.PENDING
    )
    delivery_fee = models.DecimalField(max_digits=8, decimal_places=2, default=0)
    delivery_address = models.TextField(blank=True)
    paid_at = models.DateTimeField(null=True, blank=True)
    approved_at = models.DateTimeField(null=True, blank=True)
    approved_by = models.ForeignKey(
        User, on_delete=models.SET_NULL, null=True, blank=True, related_name="orders_approved"
    )
    rejection_reason = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at"]

    def save(self, *args, **kwargs):
        if not self.total_price:
            self.total_price = self.product.price_per_kg * self.quantity_kg
        super().save(*args, **kwargs)

    @property
    def grand_total(self):
        return (self.total_price or 0) + (self.delivery_fee or 0)

    def __str__(self):
        return f"Order #{self.pk} — {self.product.name} x{self.quantity_kg}kg"


class Payment(models.Model):
    """One M-Pesa (or manual) payment attempt for an order.

    A single order may have several rows here (a failed STK push, a retry that
    succeeds, ...). `mpesa_receipt` is unique so a replayed Daraja callback can
    never credit the same transaction twice.
    """

    class Status(models.TextChoices):
        PENDING = "pending", "Pending"
        PROCESSING = "processing", "Processing"
        SUCCESS = "success", "Success"
        FAILED = "failed", "Failed"
        CANCELLED = "cancelled", "Cancelled"

    class Method(models.TextChoices):
        MPESA = "mpesa", "M-Pesa"
        CASH = "cash", "Cash on Delivery"

    order = models.ForeignKey(Order, on_delete=models.CASCADE, related_name="payments")
    orders = models.ManyToManyField(Order, related_name="group_payments", blank=True)
    order_reference = models.CharField(max_length=64, blank=True)
    buyer = models.ForeignKey(
        User, on_delete=models.SET_NULL, null=True, blank=True, related_name="payments"
    )
    initiated_by = models.ForeignKey(
        User, on_delete=models.SET_NULL, null=True, blank=True, related_name="payments_initiated"
    )
    method = models.CharField(max_length=10, choices=Method.choices, default=Method.MPESA)
    amount = models.DecimalField(max_digits=10, decimal_places=2)
    phone_number = models.CharField(max_length=20, blank=True)

    status = models.CharField(max_length=12, choices=Status.choices, default=Status.PENDING)
    callback_token = models.UUIDField(default=uuid.uuid4, editable=False, unique=True)
    transaction_date = models.DateTimeField(null=True, blank=True)
    verification_response = models.JSONField(null=True, blank=True)
    merchant_request_id = models.CharField(max_length=64, blank=True)
    checkout_request_id = models.CharField(max_length=64, blank=True, db_index=True)
    mpesa_receipt = models.CharField(
        max_length=32, blank=True, null=True, unique=True, help_text="M-Pesa transaction code"
    )
    result_code = models.CharField(max_length=12, blank=True)
    result_desc = models.TextField(blank=True)
    raw_callback = models.JSONField(null=True, blank=True)

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    completed_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-created_at"]

    def save(self, *args, **kwargs):
        if not self.order_reference and self.order_id:
            self.order_reference = f"ORD-{self.order_id}"
        if not self.buyer_id and self.order_id:
            self.buyer_id = self.order.buyer_id
        super().save(*args, **kwargs)

    def __str__(self):
        return f"Payment #{self.pk} for {self.order_reference or f'order {self.order_id}'} — {self.get_status_display()}"


class FavoriteFarm(models.Model):
    """A buyer bookmarking a farmer — powers the Favorite Farms panel."""

    buyer = models.ForeignKey(User, on_delete=models.CASCADE, related_name="favorite_farms")
    farmer = models.ForeignKey(User, on_delete=models.CASCADE, related_name="favorited_by",
                                limit_choices_to={"role": User.Role.FARMER})
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        unique_together = ("buyer", "farmer")

    def __str__(self):
        return f"{self.buyer.username} ♥ {self.farmer.username}"


class Message(models.Model):
    """'Contact Farmer' messages between a buyer and a farmer, optionally
    about a specific product.

    Replies set `parent` so the frontend can group messages into a thread
    (the conversation is `sender`/`recipient` + `product`).
    """

    sender = models.ForeignKey(User, on_delete=models.CASCADE, related_name="messages_sent")
    recipient = models.ForeignKey(User, on_delete=models.CASCADE, related_name="messages_received")
    product = models.ForeignKey(Product, on_delete=models.SET_NULL, null=True, blank=True, related_name="messages")
    order = models.ForeignKey(Order, on_delete=models.SET_NULL, null=True, blank=True, related_name="messages")
    transport_request = models.ForeignKey(
        "TransportRequest", on_delete=models.SET_NULL, null=True, blank=True, related_name="messages"
    )
    job = models.ForeignKey(
        "JobPosting", on_delete=models.SET_NULL, null=True, blank=True, related_name="messages"
    )
    body = models.TextField()
    is_read = models.BooleanField(default=False)
    parent = models.ForeignKey(
        "self", on_delete=models.SET_NULL, null=True, blank=True, related_name="replies"
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return f"{self.sender.username} -> {self.recipient.username}"


class FarmingTip(models.Model):
    """Editorial/advisory content — powers 'Recommended for You' and the
    Farming Tips page. Can be seasonal or region-targeted."""

    title = models.CharField(max_length=200)
    body = models.TextField()
    icon = models.CharField(max_length=8, blank=True, help_text="Emoji shown in the UI, e.g. 🥬")
    region = models.CharField(max_length=120, blank=True, help_text="Leave blank to target all regions")
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return self.title


class WeatherAlert(models.Model):
    """Storm/weather warnings shown in the hero alert row and Weather tab."""

    class Severity(models.TextChoices):
        INFO = "info", "Info"
        WARNING = "warning", "Warning"
        SEVERE = "severe", "Severe"

    region = models.CharField(max_length=120)
    headline = models.CharField(max_length=150)
    detail = models.TextField(blank=True)
    severity = models.CharField(max_length=10, choices=Severity.choices, default=Severity.INFO)
    starts_at = models.DateTimeField()
    ends_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-starts_at"]

    def __str__(self):
        return f"{self.region}: {self.headline}"


class MarketPrice(models.Model):
    """Daily/weekly reference price per crop per region — powers the
    Market Price alert card and price prediction features."""

    crop_name = models.CharField(max_length=120)
    region = models.CharField(max_length=120)
    price_per_kg = models.DecimalField(max_digits=8, decimal_places=2)
    recorded_at = models.DateField()

    class Meta:
        ordering = ["-recorded_at"]
        unique_together = ("crop_name", "region", "recorded_at")

    def __str__(self):
        return f"{self.crop_name} ({self.region}) — {self.price_per_kg}/kg on {self.recorded_at}"


class DiseaseReport(models.Model):
    """A leaf photo submitted for AI disease detection, plus the model's
    result. `predicted_label`/`confidence` are filled in by whatever
    classifier is wired up in services/disease_detection.py."""

    farmer = models.ForeignKey(User, on_delete=models.CASCADE, related_name="disease_reports")
    image = models.ImageField(upload_to="disease_reports/")
    predicted_label = models.CharField(max_length=120, blank=True)
    confidence = models.FloatField(null=True, blank=True)
    recommendation = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return f"Report #{self.pk} — {self.predicted_label or 'pending'}"


class ExpertQuestion(models.Model):
    """'Ask an Agronomist' submissions — routed to admin/expert users to
    answer, powering the Expert Help tab."""

    class Status(models.TextChoices):
        OPEN = "open", "Open"
        ANSWERED = "answered", "Answered"

    asked_by = models.ForeignKey(User, on_delete=models.CASCADE, related_name="expert_questions")
    question = models.TextField()
    answer = models.TextField(blank=True)
    answered_by = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, blank=True,
                                     related_name="expert_answers")
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.OPEN)
    created_at = models.DateTimeField(auto_now_add=True)
    answered_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return f"Q#{self.pk} by {self.asked_by.username} ({self.status})"


class PasswordResetCode(models.Model):
    """Short-lived 6-digit code sent to the user's email for password reset."""

    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name="reset_codes")
    code = models.CharField(max_length=6)
    created_at = models.DateTimeField(auto_now_add=True)
    is_used = models.BooleanField(default=False)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return f"Reset code for {self.user.email}"


class DriverProfile(models.Model):
    """Driver/Transporter profile with verification and licensing details."""

    class VerificationStatus(models.TextChoices):
        PENDING = "pending", "Pending Verification"
        VERIFIED = "verified", "Verified"
        REJECTED = "rejected", "Rejected"
        SUSPENDED = "suspended", "Suspended"

    user = models.OneToOneField(User, on_delete=models.CASCADE, related_name="driver_profile")
    national_id = models.CharField(max_length=20, unique=True)
    driving_license_number = models.CharField(max_length=50, unique=True)
    driving_license_class = models.CharField(max_length=10, blank=True, help_text="License class (e.g., B, C, CE)")
    driving_license_expiry = models.DateField()
    experience_years = models.PositiveIntegerField(default=0, help_text="Years of driving experience")
    county = models.CharField(max_length=120, help_text="e.g., Kisii, Nairobi")
    town = models.CharField(max_length=120, help_text="e.g., Kisii Town")
    areas_served = models.TextField(help_text="Comma-separated list of areas/routes served")
    emergency_contact = models.CharField(max_length=120)
    emergency_contact_phone = models.CharField(max_length=20)
    verification_status = models.CharField(
        max_length=15, choices=VerificationStatus.choices, default=VerificationStatus.PENDING
    )
    verified_at = models.DateTimeField(null=True, blank=True)
    verified_by = models.ForeignKey(
        User, on_delete=models.SET_NULL, null=True, blank=True, related_name="drivers_verified"
    )
    rejection_reason = models.TextField(blank=True, help_text="Reason for rejection/suspension")
    average_rating = models.DecimalField(max_digits=3, decimal_places=2, default=5.0)
    total_jobs_completed = models.PositiveIntegerField(default=0)
    total_earnings = models.DecimalField(max_digits=12, decimal_places=2, default=0)
    is_available = models.BooleanField(default=True, help_text="Whether driver is currently accepting jobs")
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    # Verification documents
    national_id_document = models.ImageField(upload_to="verification_docs/driver_national_id/", blank=True, null=True)
    driving_license_photo = models.ImageField(upload_to="verification_docs/driving_license/", blank=True, null=True)
    vehicle_logbook = models.ImageField(upload_to="verification_docs/vehicle_logbook/", blank=True, null=True)
    insurance_document = models.ImageField(upload_to="verification_docs/insurance/", blank=True, null=True)

    def __str__(self):
        return f"{self.user.get_full_name() or self.user.username} (Driver)"

    class Meta:
        ordering = ["-created_at"]


class Vehicle(models.Model):
    """Vehicles owned by drivers for transport."""

    class VehicleType(models.TextChoices):
        MOTORCYCLE = "motorcycle", "Motorcycle"
        TUKTUK = "tuktuk", "Tuk-tuk"
        PICKUP = "pickup", "Pickup"
        VAN = "van", "Van"
        SMALL_TRUCK = "small_truck", "Small Truck"
        MEDIUM_TRUCK = "medium_truck", "Medium Truck"
        LARGE_TRUCK = "large_truck", "Large Truck"
        LORRY = "lorry", "Lorry"
        TRUCK = "truck", "Truck"
        OTHER = "other", "Other"

    class AvailabilityStatus(models.TextChoices):
        AVAILABLE = "available", "Available"
        IN_USE = "in_use", "In Use"
        MAINTENANCE = "maintenance", "Under Maintenance"
        UNAVAILABLE = "unavailable", "Unavailable"

    driver = models.ForeignKey(DriverProfile, on_delete=models.CASCADE, related_name="vehicles")
    registration_number = models.CharField(max_length=20, unique=True)
    vehicle_type = models.CharField(max_length=15, choices=VehicleType.choices)
    make_model = models.CharField(max_length=150, help_text="e.g., Toyota Hilux")
    year = models.PositiveIntegerField()
    max_capacity_kg = models.PositiveIntegerField(help_text="Maximum carrying capacity in kg")
    photo = models.ImageField(upload_to="vehicles/", blank=True, null=True)
    insurance_status = models.BooleanField(default=False, help_text="Is vehicle insured?")
    insurance_expiry = models.DateField(null=True, blank=True)
    inspection_status = models.BooleanField(default=False, help_text="Has vehicle passed inspection?")
    availability_status = models.CharField(
        max_length=15, choices=AvailabilityStatus.choices, default=AvailabilityStatus.AVAILABLE
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        return f"{self.make_model} ({self.registration_number})"

    class Meta:
        ordering = ["-created_at"]


class TransportRequest(models.Model):
    """Request for transport of agricultural products from farmer/buyer."""

    class Status(models.TextChoices):
        PENDING = "pending", "Pending"
        DRIVER_REQUESTED = "driver_requested", "Driver Requested"
        ACCEPTED = "accepted", "Accepted by Driver"
        REJECTED = "rejected", "Rejected"
        DRIVER_ASSIGNED = "driver_assigned", "Driver Assigned"
        PICKUP_CONFIRMED = "pickup_confirmed", "Pickup Confirmed"
        PICKED_UP = "picked_up", "Picked Up"
        IN_TRANSIT = "in_transit", "In Transit"
        DELIVERED = "delivered", "Delivered"
        COMPLETED = "completed", "Completed"
        CANCELLED = "cancelled", "Cancelled"

    farmer = models.ForeignKey(
        User, on_delete=models.CASCADE, null=True, blank=True, related_name="transport_requests",
        limit_choices_to={"role": User.Role.FARMER}
    )
    requester = models.ForeignKey(
        User, on_delete=models.SET_NULL, null=True, blank=True, related_name="transport_requests_created"
    )
    order = models.OneToOneField(Order, on_delete=models.SET_NULL, null=True, blank=True, related_name="transport")
    product = models.ForeignKey(Product, on_delete=models.CASCADE, null=True, blank=True, related_name="transport_requests")
    cargo_description = models.CharField(max_length=250, blank=True)
    buyer = models.ForeignKey(
        User, on_delete=models.SET_NULL, null=True, blank=True, related_name="transport_requests_received",
        limit_choices_to={"role": User.Role.BUYER}
    )
    preferred_driver = models.ForeignKey(
        DriverProfile, on_delete=models.SET_NULL, null=True, blank=True, related_name="direct_transport_requests"
    )
    preferred_vehicle = models.ForeignKey(
        Vehicle, on_delete=models.SET_NULL, null=True, blank=True, related_name="transport_requests"
    )
    quantity_kg = models.PositiveIntegerField()
    estimated_weight_kg = models.PositiveIntegerField()
    pickup_location = models.CharField(max_length=250)
    pickup_town = models.CharField(max_length=120)
    destination = models.CharField(max_length=250)
    destination_town = models.CharField(max_length=120)
    preferred_pickup_date = models.DateField()
    preferred_pickup_time = models.TimeField(null=True, blank=True)
    delivery_deadline = models.DateField()
    special_instructions = models.TextField(blank=True)
    proposed_transport_fee = models.DecimalField(max_digits=10, decimal_places=2)
    transport_status = models.CharField(
        max_length=20, choices=Status.choices, default=Status.PENDING
    )
    assigned_driver = models.ForeignKey(
        DriverProfile, on_delete=models.SET_NULL, null=True, blank=True, related_name="transport_assignments"
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        label = self.product.name if self.product_id else (self.cargo_description or "Produce")
        return f"Transport #{self.pk} - {label}"

    class Meta:
        ordering = ["-created_at"]


class TransportAssignment(models.Model):
    """Record of driver accepting/rejecting a transport request."""

    class AssignmentStatus(models.TextChoices):
        REQUESTED = "requested", "Driver Requested"
        ACCEPTED = "accepted", "Accepted"
        REJECTED = "rejected", "Rejected"
        CANCELLED = "cancelled", "Cancelled"

    transport_request = models.ForeignKey(TransportRequest, on_delete=models.CASCADE, related_name="assignments")
    driver = models.ForeignKey(DriverProfile, on_delete=models.CASCADE, related_name="assignments")
    vehicle = models.ForeignKey(Vehicle, on_delete=models.SET_NULL, null=True, blank=True)
    assignment_status = models.CharField(
        max_length=15, choices=AssignmentStatus.choices, default=AssignmentStatus.REQUESTED
    )
    requested_at = models.DateTimeField(auto_now_add=True)
    accepted_at = models.DateTimeField(null=True, blank=True)
    rejected_at = models.DateTimeField(null=True, blank=True)
    rejection_reason = models.TextField(blank=True)

    def __str__(self):
        return f"{self.driver} -> {self.transport_request}"

    class Meta:
        ordering = ["-requested_at"]
        unique_together = ("transport_request", "driver")


class DeliveryUpdate(models.Model):
    """Progress updates on a delivery."""

    class UpdateType(models.TextChoices):
        ACCEPTED = "accepted", "Accepted"
        GOING_TO_PICKUP = "going_to_pickup", "Going to Pickup"
        ARRIVED_AT_PICKUP = "arrived_at_pickup", "Arrived at Pickup"
        PRODUCE_PICKED_UP = "produce_picked_up", "Produce Picked Up"
        IN_TRANSIT = "in_transit", "In Transit"
        ARRIVED_AT_DESTINATION = "arrived_at_destination", "Arrived at Destination"
        DELIVERED = "delivered", "Delivered"
        COMPLETED = "completed", "Completed"

    transport_request = models.ForeignKey(TransportRequest, on_delete=models.CASCADE, related_name="delivery_updates")
    update_type = models.CharField(max_length=25, choices=UpdateType.choices)
    notes = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"{self.transport_request} - {self.update_type}"

    class Meta:
        ordering = ["-created_at"]


class DriverReview(models.Model):
    """Ratings and reviews for drivers from farmers/buyers."""

    transport_request = models.OneToOneField(
        TransportRequest, on_delete=models.CASCADE, related_name="driver_review", null=True, blank=True
    )
    driver = models.ForeignKey(DriverProfile, on_delete=models.CASCADE, related_name="reviews")
    reviewer = models.ForeignKey(User, on_delete=models.CASCADE, related_name="driver_reviews_given")
    rating = models.PositiveIntegerField(choices=[(i, str(i)) for i in range(1, 6)])  # 1-5 stars
    review_text = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"{self.driver} - {self.rating}★"

    class Meta:
        ordering = ["-created_at"]
        unique_together = ("driver", "transport_request")


class DriverEarning(models.Model):
    """Track driver earnings from completed jobs."""

    class PaymentStatus(models.TextChoices):
        UNPAID = "unpaid", "Unpaid"
        PENDING = "pending", "Pending"
        PAID = "paid", "Paid"
        FAILED = "failed", "Failed"
        REFUNDED = "refunded", "Refunded"

    driver = models.ForeignKey(DriverProfile, on_delete=models.CASCADE, related_name="earnings")
    transport_request = models.OneToOneField(TransportRequest, on_delete=models.CASCADE, related_name="earning")
    amount = models.DecimalField(max_digits=10, decimal_places=2)
    payment_status = models.CharField(
        max_length=10, choices=PaymentStatus.choices, default=PaymentStatus.UNPAID
    )
    payment_reference = models.CharField(max_length=100, blank=True, help_text="M-Pesa transaction ID")
    payment_method = models.CharField(max_length=50, blank=True, default="M-Pesa")
    created_at = models.DateTimeField(auto_now_add=True)
    paid_at = models.DateTimeField(null=True, blank=True)

    def __str__(self):
        return f"{self.driver} - KSh {self.amount}"

    class Meta:
        ordering = ["-created_at"]


# Create your models here.


class PaymentNotification(models.Model):
    """In-app notification for admins, sellers, and buyers on payment/approval events."""

    recipient = models.ForeignKey(User, on_delete=models.CASCADE, related_name="payment_notifications")
    order = models.ForeignKey(Order, on_delete=models.SET_NULL, null=True, blank=True)
    notification_type = models.CharField(max_length=32, blank=True)
    link_view = models.CharField(max_length=40, blank=True)
    message = models.TextField()
    created_at = models.DateTimeField(auto_now_add=True)
    is_read = models.BooleanField(default=False)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return f"Notification to {self.recipient.username} for Order #{self.order_id}"


class ProductImage(models.Model):
    """Curated library of real agricultural product photographs.

    Farmers pick one of these when listing a product (or upload their own).
    `keywords` holds comma-separated aliases so "sukuma wiki" also matches
    "collard greens", "dhania" matches "coriander", etc.
    """

    class Category(models.TextChoices):
        GRAINS = "grains", "Grains & Cereals"
        VEGETABLES = "vegetables", "Vegetables"
        FRUITS = "fruits", "Fruits"
        LEGUMES = "legumes", "Legumes & Pulses"
        TUBERS = "tubers", "Tubers & Roots"
        HERBS = "herbs", "Herbs & Spices"
        LIVESTOCK = "livestock", "Livestock & Animal Products"
        SUPPLIES = "supplies", "Farm Supplies & Inputs"
        OTHER = "other", "Other"

    title = models.CharField(max_length=150)
    category = models.CharField(max_length=15, choices=Category.choices, default=Category.OTHER)
    keywords = models.TextField(
        blank=True,
        help_text="Comma-separated aliases used to match product names, e.g. 'sukuma wiki, collard greens, sukuma'",
    )
    image = models.ImageField(upload_to="product_library/")
    is_active = models.BooleanField(default=True, help_text="Only active images appear in the farmer picker")
    source = models.CharField(max_length=200, blank=True, help_text="Where the photo came from, e.g. Unsplash, Pexels")
    license_note = models.CharField(max_length=200, blank=True, help_text="License / usage note")
    attribution = models.CharField(max_length=200, blank=True, help_text="Photographer / attribution")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["category", "title"]

    def __str__(self):
        return f"{self.title} ({self.get_category_display()})"


class OrderApprovalAudit(models.Model):
    """Immutable record of each administrator's paid-order decision."""

    order = models.ForeignKey(Order, on_delete=models.CASCADE, related_name="approval_audit")
    administrator = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, related_name="order_decisions")
    decision = models.CharField(max_length=10, choices=Order.ApprovalStatus.choices)
    note = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return f"Order #{self.order_id}: {self.decision}"


class JobPosting(models.Model):
    """Smart Agric Jobs — agricultural employment and driver opportunities."""

    class Category(models.TextChoices):
        DELIVERY_DRIVER = "delivery_driver", "Delivery Driver"
        FARM_TRANSPORTATION = "farm_transportation", "Farm Transportation"
        PRODUCE_COLLECTION = "produce_collection", "Produce Collection"
        AGRICULTURAL_LOGISTICS = "agricultural_logistics", "Agricultural Logistics"
        GENERAL_FARM_WORK = "general_farm_work", "General Farm Work"
        LOADING_OFFLOADING = "loading_offloading", "Loading & Offloading"
        WAREHOUSE_WORK = "warehouse_work", "Warehouse Work"
        HARVESTING = "harvesting", "Harvesting (Maize / Vegetables)"
        PLANTING_WEEDING = "planting_weeding", "Planting & Weeding"
        IRRIGATION_GREENHOUSE = "irrigation_greenhouse", "Irrigation & Greenhouse"
        LIVESTOCK_POULTRY = "livestock_poultry", "Livestock & Poultry Attendant"
        FARM_SUPERVISION = "farm_supervision", "Farm Supervision & Management"
        SORTING_PACKAGING = "sorting_packaging", "Produce Sorting & Packaging"
        OTHER = "other", "Other"

    class EmploymentType(models.TextChoices):
        FULL_TIME = "full_time", "Full-time"
        PART_TIME = "part_time", "Part-time"
        CASUAL = "casual", "Casual"
        TEMPORARY = "temporary", "Temporary"
        CONTRACT = "contract", "Contract"
        DAILY_WORK = "daily_work", "Daily work"
        SEASONAL_WORK = "seasonal_work", "Seasonal work"

    class PaymentArrangement(models.TextChoices):
        PER_DAY = "per_day", "Per day"
        PER_HOUR = "per_hour", "Per hour"
        PER_TASK = "per_task", "Per task"
        PER_WEEK = "per_week", "Per week"
        PER_MONTH = "per_month", "Per month"
        NEGOTIABLE = "negotiable", "Negotiable"

    class Status(models.TextChoices):
        OPEN = "open", "Open"
        CLOSED = "closed", "Closed"
        FILLED = "filled", "Filled"
        INACTIVE = "inactive", "Inactive"

    employer = models.ForeignKey(User, on_delete=models.CASCADE, related_name="job_postings")
    employer_type = models.CharField(max_length=15, blank=True)
    title = models.CharField(max_length=150)
    category = models.CharField(max_length=32, choices=Category.choices, default=Category.GENERAL_FARM_WORK)
    description = models.TextField()
    required_skills = models.TextField(blank=True)
    workers_needed = models.PositiveIntegerField(default=1, validators=[MinValueValidator(1)])
    location = models.CharField(max_length=160)
    employment_type = models.CharField(
        max_length=20, choices=EmploymentType.choices, default=EmploymentType.CASUAL
    )
    payment_amount = models.DecimalField(
        max_digits=10, decimal_places=2, default=0, validators=[MinValueValidator(0)]
    )
    payment_arrangement = models.CharField(
        max_length=20, choices=PaymentArrangement.choices, default=PaymentArrangement.PER_DAY
    )
    start_date = models.DateField(null=True, blank=True)
    duration = models.CharField(max_length=100, blank=True)
    application_deadline = models.DateField(null=True, blank=True)
    contact_info = models.CharField(max_length=160)
    status = models.CharField(max_length=15, choices=Status.choices, default=Status.OPEN)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at"]

    def save(self, *args, **kwargs):
        if not self.employer_type and self.employer_id:
            self.employer_type = self.employer.role
        super().save(*args, **kwargs)

    def __str__(self):
        return f"{self.title} ({self.location})"


class JobApplication(models.Model):
    """Application submitted by a driver or job seeker for a JobPosting."""

    class Status(models.TextChoices):
        SUBMITTED = "submitted", "Submitted"
        UNDER_REVIEW = "under_review", "Under Review"
        SHORTLISTED = "shortlisted", "Shortlisted"
        ACCEPTED = "accepted", "Accepted"
        REJECTED = "rejected", "Rejected"
        WITHDRAWN = "withdrawn", "Withdrawn"

    job = models.ForeignKey(JobPosting, on_delete=models.CASCADE, related_name="applications")
    applicant = models.ForeignKey(User, on_delete=models.CASCADE, related_name="job_applications")
    applicant_name = models.CharField(max_length=150)
    phone = models.CharField(max_length=30)
    email = models.EmailField(blank=True)
    location = models.CharField(max_length=120, blank=True)
    experience = models.TextField(blank=True)
    skills = models.TextField(blank=True)
    cover_note = models.TextField(blank=True)
    cv_file = models.FileField(upload_to="job_cvs/", blank=True, null=True)
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.SUBMITTED)
    employer_notes = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at"]
        unique_together = ("job", "applicant")

    def __str__(self):
        return f"{self.applicant_name} -> {self.job.title}"

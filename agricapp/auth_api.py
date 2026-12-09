"""Authentication API endpoints for user signup, login, and logout."""

import json
from django.http import JsonResponse
from django.contrib.auth import authenticate, get_user_model, login, logout
from django.views.decorators.http import require_http_methods
from django.views.decorators.csrf import ensure_csrf_cookie
from rest_framework_simplejwt.tokens import RefreshToken
from .models import DriverProfile, FarmerProfile, BuyerProfile

User = get_user_model()


def _tokens_for(user):
    """JWT pair the frontend stores and sends as 'Authorization: Bearer ...'."""
    refresh = RefreshToken.for_user(user)
    refresh['role'] = user.role
    return {"access": str(refresh.access_token), "refresh": str(refresh)}


@require_http_methods(["POST"])
@ensure_csrf_cookie
def api_signup(request):
    """
    API endpoint for user registration (Farmer/Buyer/Driver).

    Supports both JSON and FormData (for file uploads).
    """
    # Handle both JSON and FormData
    content_type = request.content_type
    if content_type and 'multipart/form-data' in content_type:
        data = request.POST
        files = request.FILES
    else:
        try:
            data = json.loads(request.body)
            files = {}
        except json.JSONDecodeError:
            return JsonResponse({"success": False, "error": "Invalid JSON"}, status=400)

    # Validation
    email = data.get("email", "").lower().strip()
    password = data.get("password", "")
    role = data.get("role", "buyer")

    if not email or not password:
        return JsonResponse(
            {"success": False, "error": "Email and password required"},
            status=400
        )

    if len(password) < 8:
        return JsonResponse(
            {"success": False, "error": "Password must be at least 8 characters"},
            status=400
        )

    if role not in ["farmer", "buyer", "driver"]:
        return JsonResponse(
            {"success": False, "error": "Invalid role"},
            status=400
        )

    # Check if email already exists
    if User.objects.filter(email=email).exists():
        return JsonResponse(
            {"success": False, "error": "Email already registered"},
            status=400
        )

    try:
        # Create user
        username = email.split("@")[0] + str(User.objects.count())
        user = User.objects.create_user(
            username=username,
            email=email,
            password=password,
            first_name=data.get("first_name", ""),
            last_name=data.get("last_name", ""),
            role=role,
        )

        # Save basic contact/location on user
        user.phone = data.get("phone", "")
        user.country = data.get("country", "")
        user.location = data.get("location", "")
        user.verification_status = User.VerificationStatus.PENDING
        user.save()

        # Create role-specific profile
        if role == "farmer":
            farmer_profile = FarmerProfile.objects.create(
                user=user,
                farm_name=data.get("farm_name", ""),
                national_id=data.get("national_id", ""),
                county=data.get("county", ""),
                sub_county=data.get("sub_county", ""),
                farm_location=data.get("farm_location", ""),
                agricultural_activities=data.get("agricultural_activities", ""),
                products_intended=data.get("products_intended", ""),
            )

            # Handle file uploads for farmer
            if 'national_id_document' in files:
                farmer_profile.national_id_document = files['national_id_document']
            if 'farm_photo' in files:
                farmer_profile.farm_photo = files['farm_photo']
            if 'cooperative_membership' in files:
                farmer_profile.cooperative_membership = files['cooperative_membership']
            if 'additional_evidence' in files:
                farmer_profile.additional_evidence = files['additional_evidence']
            farmer_profile.save()

        elif role == "buyer":
            buyer_profile = BuyerProfile.objects.create(
                user=user,
                county=data.get("county", ""),
                delivery_location=data.get("delivery_location", ""),
                buyer_category=data.get("buyer_category", "individual"),
            )

            # Handle file uploads for buyer
            if 'business_registration_document' in files:
                buyer_profile.business_registration_document = files['business_registration_document']
            buyer_profile.save()

        elif role == "driver":
            # Driver profile needs additional info
            driver_profile = DriverProfile.objects.create(
                user=user,
                national_id=data.get("national_id", ""),
                driving_license_number=data.get("driving_license_number", data.get("driving_license", "")),
                driving_license_class=data.get("driving_license_class", ""),
                driving_license_expiry=data.get("driving_license_expiry", data.get("license_expiry")),
                experience_years=int(data.get("experience_years", 0)) if data.get("experience_years") is not None else 0,
                county=data.get("county", ""),
                town=data.get("town", ""),
                areas_served=data.get("areas_served", ""),
                emergency_contact=data.get("emergency_contact", data.get("emergency_contact_name", "")),
                emergency_contact_phone=data.get("emergency_contact_phone", ""),
                verification_status=DriverProfile.VerificationStatus.PENDING
            )

            # Handle file uploads for driver
            if 'national_id_document' in files:
                driver_profile.national_id_document = files['national_id_document']
            if 'driving_license_photo' in files:
                driver_profile.driving_license_photo = files['driving_license_photo']
            if 'vehicle_logbook' in files:
                driver_profile.vehicle_logbook = files['vehicle_logbook']
            if 'insurance_document' in files:
                driver_profile.insurance_document = files['insurance_document']
            driver_profile.save()

        return JsonResponse({
            "success": True,
            "message": "Account created successfully! Your account is pending verification.",
            **_tokens_for(user),
            "user": {
                "id": user.id,
                "username": user.username,
                "email": user.email,
                "role": user.role,
                "verification_status": user.verification_status,
            }
        })

    except Exception as e:
        return JsonResponse(
            {"success": False, "error": str(e)},
            status=500
        )


@require_http_methods(["POST"])
@ensure_csrf_cookie
def api_login(request):
    """
    API endpoint for user login (email or phone-based).

    Expected POST data:
    {
        "email": "user@example.com or phone number",
        "password": "password123"
    }
    """
    try:
        data = json.loads(request.body)
    except json.JSONDecodeError:
        return JsonResponse({"success": False, "error": "Invalid JSON"}, status=400)

    login_value = data.get("email", "").strip()
    password = data.get("password", "")

    if not login_value or not password:
        return JsonResponse(
            {"success": False, "error": "Email/phone and password required"},
            status=400
        )

    # Find user by email or phone
    user = None
    if "@" in login_value:
        user = User.objects.filter(email=login_value.lower()).first()
    else:
        user = User.objects.filter(phone=login_value).first()

    if not user:
        return JsonResponse(
            {"success": False, "error": "Invalid email/phone or password"},
            status=401
        )

    # Authenticate
    if not user.check_password(password):
        return JsonResponse(
            {"success": False, "error": "Invalid email/phone or password"},
            status=401
        )

    if not user.is_active:
        return JsonResponse(
            {"success": False, "error": "Account is inactive"},
            status=403
        )

    # Login user
    login(request, user)

    # Determine redirect URL
    redirect_url = '/'
    if user.role == 'driver':
        redirect_url = '/driver/dashboard/'
    elif user.role == 'admin':
        redirect_url = '/admin/'

    return JsonResponse({
        "success": True,
        "message": "Login successful!",
        **_tokens_for(user),
        "user": {
            "id": user.id,
            "username": user.username,
            "email": user.email,
            "first_name": user.first_name,
            "last_name": user.last_name,
            "role": user.role,
            "verification_status": user.verification_status,
        },
        "redirect_url": redirect_url
    })


@require_http_methods(["POST"])
def api_logout(request):
    """Logout the current user."""
    logout(request)
    return JsonResponse({"success": True, "message": "Logged out successfully"})

"""Driver-related views for the agricultural marketplace."""

from django.shortcuts import render, redirect, get_object_or_404
from django.contrib.auth.decorators import login_required
from django.contrib import messages
from django.db.models import Q, Count, Sum, Avg
from django.utils import timezone
from django.http import JsonResponse
from datetime import timedelta
from decimal import Decimal

from .models import (
    User,
    DriverProfile,
    Vehicle,
    TransportRequest,
    TransportAssignment,
    DeliveryUpdate,
    DriverReview,
    DriverEarning,
)
from .forms import (
    DriverRegistrationForm,
    DriverProfileUpdateForm,
    VehicleForm,
    TransportRequestForm,
    DeliveryUpdateForm,
    DriverReviewForm,
)


# ==================== DRIVER REGISTRATION & PROFILE ====================


def driver_registration(request):
    """Handle driver registration."""
    if request.method == "POST":
        form = DriverRegistrationForm(request.POST, request.FILES)
        if form.is_valid():
            user = form.save()
            user.role = User.Role.DRIVER
            user.save()
            messages.success(
                request,
                "Registration successful! Your profile is pending verification by admin.",
            )
            return redirect("driver:dashboard")
    else:
        form = DriverRegistrationForm()
    return render(request, "driver/registration.html", {"form": form})


@login_required
def driver_dashboard(request):
    """Driver dashboard with statistics."""
    if not hasattr(request.user, "driver_profile"):
        return redirect("driver:registration")

    driver = request.user.driver_profile

    # Get statistics
    active_jobs = TransportRequest.objects.filter(
        assigned_driver=driver,
        transport_status__in=[
            TransportRequest.Status.ACCEPTED,
            TransportRequest.Status.DRIVER_ASSIGNED,
            TransportRequest.Status.PICKUP_CONFIRMED,
            TransportRequest.Status.PICKED_UP,
            TransportRequest.Status.IN_TRANSIT,
        ],
    ).count()

    completed_jobs = TransportRequest.objects.filter(
        assigned_driver=driver, transport_status=TransportRequest.Status.COMPLETED
    ).count()

    available_jobs = TransportRequest.objects.filter(
        transport_status=TransportRequest.Status.PENDING,
        assigned_driver__isnull=True,
    ).count()

    pending_requests = TransportAssignment.objects.filter(
        driver=driver, assignment_status=TransportAssignment.AssignmentStatus.REQUESTED
    ).count()

    context = {
        "driver": driver,
        "active_jobs": active_jobs,
        "completed_jobs": completed_jobs,
        "available_jobs": available_jobs,
        "pending_requests": pending_requests,
        "average_rating": driver.average_rating,
    }
    return render(request, "driver/dashboard.html", context)


@login_required
def driver_profile(request):
    """View and edit driver profile."""
    if not hasattr(request.user, "driver_profile"):
        return redirect("driver:registration")

    driver = request.user.driver_profile

    if request.method == "POST":
        form = DriverProfileUpdateForm(request.POST, instance=driver)
        if form.is_valid():
            form.save()
            messages.success(request, "Profile updated successfully!")
            return redirect("driver:profile")
    else:
        form = DriverProfileUpdateForm(instance=driver)

    # Get verification status
    is_verified = driver.verification_status == DriverProfile.VerificationStatus.VERIFIED

    context = {
        "driver": driver,
        "form": form,
        "is_verified": is_verified,
        "vehicles": driver.vehicles.all(),
        "reviews": driver.reviews.all()[:5],
    }
    return render(request, "driver/profile.html", context)


# ==================== VEHICLE MANAGEMENT ====================


@login_required
def vehicle_list(request):
    """List all driver's vehicles."""
    if not hasattr(request.user, "driver_profile"):
        return redirect("driver:registration")

    vehicles = request.user.driver_profile.vehicles.all()
    context = {"vehicles": vehicles}
    return render(request, "driver/vehicle_list.html", context)


@login_required
def vehicle_create(request):
    """Create a new vehicle."""
    if not hasattr(request.user, "driver_profile"):
        return redirect("driver:registration")

    if request.method == "POST":
        form = VehicleForm(request.POST, request.FILES)
        if form.is_valid():
            vehicle = form.save(commit=False)
            vehicle.driver = request.user.driver_profile
            vehicle.save()
            messages.success(request, "Vehicle added successfully!")
            return redirect("driver:vehicle_list")
    else:
        form = VehicleForm()

    context = {"form": form}
    return render(request, "driver/vehicle_form.html", context)


@login_required
def vehicle_update(request, vehicle_id):
    """Update vehicle details."""
    if not hasattr(request.user, "driver_profile"):
        return redirect("driver:registration")

    vehicle = get_object_or_404(
        Vehicle, id=vehicle_id, driver=request.user.driver_profile
    )

    if request.method == "POST":
        form = VehicleForm(request.POST, request.FILES, instance=vehicle)
        if form.is_valid():
            form.save()
            messages.success(request, "Vehicle updated successfully!")
            return redirect("driver:vehicle_list")
    else:
        form = VehicleForm(instance=vehicle)

    context = {"form": form, "vehicle": vehicle}
    return render(request, "driver/vehicle_form.html", context)


@login_required
def vehicle_delete(request, vehicle_id):
    """Delete a vehicle."""
    if not hasattr(request.user, "driver_profile"):
        return redirect("driver:registration")

    vehicle = get_object_or_404(
        Vehicle, id=vehicle_id, driver=request.user.driver_profile
    )

    if request.method == "POST":
        vehicle.delete()
        messages.success(request, "Vehicle deleted!")
        return redirect("driver:vehicle_list")

    context = {"vehicle": vehicle}
    return render(request, "driver/vehicle_confirm_delete.html", context)


# ==================== TRANSPORT JOBS ====================


@login_required
def available_jobs(request):
    """List available transport jobs for driver."""
    if not hasattr(request.user, "driver_profile"):
        return redirect("driver:registration")

    driver = request.user.driver_profile

    # Only verified drivers can see available jobs
    if driver.verification_status != DriverProfile.VerificationStatus.VERIFIED:
        messages.warning(request, "You must be verified to view available jobs.")
        return render(request, "driver/available_jobs.html", {"jobs": []})

    # Get available jobs that match driver's location and vehicle capacity
    jobs = TransportRequest.objects.filter(
        transport_status=TransportRequest.Status.PENDING,
        assigned_driver__isnull=True,
    )

    # Filter by location match
    jobs = jobs.filter(
        Q(pickup_town=driver.town) | Q(destination_town=driver.town)
    )

    # Filter by vehicle availability
    available_vehicles = driver.vehicles.filter(
        availability_status=Vehicle.AvailabilityStatus.AVAILABLE
    )
    jobs = jobs.filter(
        estimated_weight_kg__lte=available_vehicles.aggregate(
            max_cap=Sum("max_capacity_kg")
        )["max_cap"]
        or 0
    )

    # Sorting options
    sort_by = request.GET.get("sort", "-created_at")
    jobs = jobs.order_by(sort_by)

    context = {"jobs": jobs, "driver": driver}
    return render(request, "driver/available_jobs.html", context)


@login_required
def job_detail(request, job_id):
    """View details of a specific transport job."""
    if not hasattr(request.user, "driver_profile"):
        return redirect("driver:registration")

    job = get_object_or_404(TransportRequest, id=job_id)
    driver = request.user.driver_profile

    # Check if driver has already applied
    existing_assignment = TransportAssignment.objects.filter(
        transport_request=job, driver=driver
    ).first()

    context = {
        "job": job,
        "driver": driver,
        "existing_assignment": existing_assignment,
        "farmer": job.farmer,
    }
    return render(request, "driver/job_detail.html", context)


@login_required
def accept_job(request, job_id):
    """Driver accepts a transport job."""
    if request.method != "POST":
        return JsonResponse({"error": "Only POST allowed"}, status=400)

    if not hasattr(request.user, "driver_profile"):
        return JsonResponse({"error": "Not a driver"}, status=403)

    driver = request.user.driver_profile

    # Only verified drivers can accept jobs
    if driver.verification_status != DriverProfile.VerificationStatus.VERIFIED:
        return JsonResponse(
            {"error": "You must be verified to accept jobs"}, status=403
        )

    job = get_object_or_404(TransportRequest, id=job_id)

    # Prevent accepting if already assigned
    if job.assigned_driver:
        return JsonResponse({"error": "Job already assigned"}, status=400)

    # Get vehicle selection from request
    vehicle_id = request.POST.get("vehicle_id")
    if not vehicle_id:
        return JsonResponse({"error": "Vehicle selection required"}, status=400)

    vehicle = get_object_or_404(
        Vehicle, id=vehicle_id, driver=driver
    )

    # Check vehicle capacity
    if vehicle.max_capacity_kg < job.estimated_weight_kg:
        return JsonResponse(
            {"error": "Vehicle capacity insufficient"}, status=400
        )

    # Create assignment
    assignment, created = TransportAssignment.objects.get_or_create(
        transport_request=job,
        driver=driver,
        defaults={"vehicle": vehicle, "assignment_status": TransportAssignment.AssignmentStatus.ACCEPTED},
    )

    if created:
        # Update job status
        job.assigned_driver = driver
        job.transport_status = TransportRequest.Status.DRIVER_ASSIGNED
        job.save()

        messages.success(request, "Job accepted successfully!")
        return JsonResponse({"success": True, "redirect": "/driver/active-deliveries/"})
    else:
        return JsonResponse(
            {"error": "You have already applied for this job"}, status=400
        )


@login_required
def reject_job(request, job_id):
    """Driver rejects a transport job."""
    if request.method != "POST":
        return JsonResponse({"error": "Only POST allowed"}, status=400)

    if not hasattr(request.user, "driver_profile"):
        return JsonResponse({"error": "Not a driver"}, status=403)

    driver = request.user.driver_profile
    job = get_object_or_404(TransportRequest, id=job_id)

    assignment = get_object_or_404(
        TransportAssignment, transport_request=job, driver=driver
    )

    assignment.assignment_status = TransportAssignment.AssignmentStatus.REJECTED
    assignment.rejection_reason = request.POST.get("reason", "")
    assignment.rejected_at = timezone.now()
    assignment.save()

    messages.info(request, "Job rejected.")
    return JsonResponse({"success": True})


# ==================== DELIVERY TRACKING ====================


@login_required
def active_deliveries(request):
    """List driver's active deliveries."""
    if not hasattr(request.user, "driver_profile"):
        return redirect("driver:registration")

    driver = request.user.driver_profile
    deliveries = TransportRequest.objects.filter(
        assigned_driver=driver,
        transport_status__in=[
            TransportRequest.Status.ACCEPTED,
            TransportRequest.Status.DRIVER_ASSIGNED,
            TransportRequest.Status.PICKUP_CONFIRMED,
            TransportRequest.Status.PICKED_UP,
            TransportRequest.Status.IN_TRANSIT,
        ],
    )

    context = {"deliveries": deliveries}
    return render(request, "driver/active_deliveries.html", context)


@login_required
def completed_deliveries(request):
    """List driver's completed deliveries."""
    if not hasattr(request.user, "driver_profile"):
        return redirect("driver:registration")

    driver = request.user.driver_profile
    deliveries = TransportRequest.objects.filter(
        assigned_driver=driver,
        transport_status__in=[
            TransportRequest.Status.COMPLETED,
            TransportRequest.Status.DELIVERED,
        ],
    )

    context = {"deliveries": deliveries}
    return render(request, "driver/completed_deliveries.html", context)


@login_required
def delivery_tracking(request, job_id):
    """View and update delivery status."""
    if not hasattr(request.user, "driver_profile"):
        return redirect("driver:registration")

    driver = request.user.driver_profile
    job = get_object_or_404(
        TransportRequest, id=job_id, assigned_driver=driver
    )

    if request.method == "POST":
        form = DeliveryUpdateForm(request.POST)
        if form.is_valid():
            update = form.save(commit=False)
            update.transport_request = job
            update.save()

            # Update job status
            status_mapping = {
                DeliveryUpdate.UpdateType.ACCEPTED: TransportRequest.Status.ACCEPTED,
                DeliveryUpdate.UpdateType.GOING_TO_PICKUP: TransportRequest.Status.PICKUP_CONFIRMED,
                DeliveryUpdate.UpdateType.ARRIVED_AT_PICKUP: TransportRequest.Status.PICKUP_CONFIRMED,
                DeliveryUpdate.UpdateType.PRODUCE_PICKED_UP: TransportRequest.Status.PICKED_UP,
                DeliveryUpdate.UpdateType.IN_TRANSIT: TransportRequest.Status.IN_TRANSIT,
                DeliveryUpdate.UpdateType.ARRIVED_AT_DESTINATION: TransportRequest.Status.IN_TRANSIT,
                DeliveryUpdate.UpdateType.DELIVERED: TransportRequest.Status.DELIVERED,
                DeliveryUpdate.UpdateType.COMPLETED: TransportRequest.Status.COMPLETED,
            }

            job.transport_status = status_mapping.get(
                update.update_type, job.transport_status
            )
            job.save()

            # Create earning record when completed
            if update.update_type == DeliveryUpdate.UpdateType.COMPLETED:
                DriverEarning.objects.get_or_create(
                    driver=driver,
                    transport_request=job,
                    defaults={"amount": job.proposed_transport_fee},
                )
                # Update driver stats
                driver.total_jobs_completed += 1
                driver.total_earnings += job.proposed_transport_fee
                driver.save()

            messages.success(request, "Delivery status updated!")
            return redirect("driver:delivery_tracking", job_id=job_id)
    else:
        form = DeliveryUpdateForm()

    updates = job.delivery_updates.all()
    context = {
        "job": job,
        "form": form,
        "updates": updates,
    }
    return render(request, "driver/delivery_tracking.html", context)


# ==================== EARNINGS ====================


@login_required
def earnings_dashboard(request):
    """Driver earnings dashboard."""
    if not hasattr(request.user, "driver_profile"):
        return redirect("driver:registration")

    driver = request.user.driver_profile

    # Calculate earnings summary
    total_earnings = driver.total_earnings
    paid = DriverEarning.objects.filter(
        driver=driver, payment_status=DriverEarning.PaymentStatus.PAID
    ).aggregate(total=Sum("amount"))["total"] or Decimal("0")

    pending = DriverEarning.objects.filter(
        driver=driver,
        payment_status__in=[
            DriverEarning.PaymentStatus.UNPAID,
            DriverEarning.PaymentStatus.PENDING,
        ],
    ).aggregate(total=Sum("amount"))["total"] or Decimal("0")

    earnings_history = DriverEarning.objects.filter(driver=driver).order_by(
        "-created_at"
    )

    context = {
        "total_earnings": total_earnings,
        "paid": paid,
        "pending": pending,
        "earnings_history": earnings_history,
        "completed_jobs": driver.total_jobs_completed,
    }
    return render(request, "driver/earnings.html", context)


# ==================== REVIEWS & RATINGS ====================


@login_required
def driver_reviews(request):
    """View driver reviews and ratings."""
    if not hasattr(request.user, "driver_profile"):
        return redirect("driver:registration")

    driver = request.user.driver_profile
    reviews = driver.reviews.all()

    context = {
        "driver": driver,
        "reviews": reviews,
        "average_rating": driver.average_rating,
        "total_reviews": reviews.count(),
    }
    return render(request, "driver/reviews.html", context)


@login_required
def submit_review(request, job_id):
    """Submit review for completed job (for farmers/buyers)."""
    job = get_object_or_404(TransportRequest, id=job_id)

    # Check if user is farmer or buyer
    if request.user != job.farmer and request.user != job.buyer:
        return JsonResponse({"error": "Unauthorized"}, status=403)

    # Check if job is completed
    if job.transport_status != TransportRequest.Status.COMPLETED:
        return JsonResponse({"error": "Job not completed"}, status=400)

    if request.method == "POST":
        form = DriverReviewForm(request.POST)
        if form.is_valid():
            review = form.save(commit=False)
            review.driver = job.assigned_driver
            review.reviewer = request.user
            review.transport_request = job
            review.save()

            # Update driver average rating
            avg_rating = job.assigned_driver.reviews.aggregate(
                avg=Avg("rating")
            )["avg"]
            job.assigned_driver.average_rating = avg_rating or 5.0
            job.assigned_driver.save()

            messages.success(request, "Review submitted!")
            return redirect("buyer:my_orders")
    else:
        form = DriverReviewForm()

    context = {"form": form, "job": job}
    return render(request, "driver/submit_review.html", context)


# ==================== TRANSPORT REQUESTS (FARMER) ====================


@login_required
def request_transport(request):
    """Farmer requests transport for a product/order."""
    if request.user.role != User.Role.FARMER:
        messages.error(request, "Only farmers can request transport.")
        return redirect("index")

    if request.method == "POST":
        form = TransportRequestForm(request.POST)
        if form.is_valid():
            transport_request = form.save(commit=False)
            transport_request.farmer = request.user
            transport_request.save()

            messages.success(request, "Transport request created!")
            return redirect("farmer:my_products")
    else:
        form = TransportRequestForm()

    context = {"form": form}
    return render(request, "transport/request_transport.html", context)


@login_required
def my_transport_requests(request):
    """Farmer's transport requests."""
    if request.user.role != User.Role.FARMER:
        return redirect("index")

    requests_list = TransportRequest.objects.filter(farmer=request.user)

    context = {"transport_requests": requests_list}
    return render(request, "transport/my_transport_requests.html", context)


@login_required
def find_driver(request):
    """Farmer/buyer finds a driver."""
    drivers = DriverProfile.objects.filter(
        verification_status=DriverProfile.VerificationStatus.VERIFIED
    )

    # Filtering options
    county = request.GET.get("county")
    if county:
        drivers = drivers.filter(county=county)

    location = request.GET.get("location")
    if location:
        drivers = drivers.filter(town__icontains=location)

    min_rating = request.GET.get("min_rating", 0)
    if min_rating:
        drivers = drivers.filter(average_rating__gte=float(min_rating))

    context = {
        "drivers": drivers,
        "selected_county": county,
        "selected_location": location,
    }
    return render(request, "transport/find_driver.html", context)


@login_required
def driver_public_profile(request, driver_id):
    """Public driver profile."""
    driver = get_object_or_404(DriverProfile, id=driver_id)

    # Don't show suspended drivers
    if driver.verification_status == DriverProfile.VerificationStatus.SUSPENDED:
        return JsonResponse({"error": "Driver profile not available"}, status=404)

    reviews = driver.reviews.all()

    context = {
        "driver": driver,
        "vehicles": driver.vehicles.filter(
            availability_status=Vehicle.AvailabilityStatus.AVAILABLE
        ),
        "reviews": reviews,
        "average_rating": driver.average_rating,
        "total_jobs": driver.total_jobs_completed,
    }
    return render(request, "driver/public_profile.html", context)

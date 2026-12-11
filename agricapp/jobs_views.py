"""Smart Agric Jobs — Agricultural Employment and Driver Opportunities.

Endpoints:
    GET/POST   /api/jobs/                         — list/filter open jobs; farmers & buyers post jobs
    GET/PATCH/DELETE /api/jobs/{id}/              — detail, owner edit/delete
    GET        /api/jobs/mine/                    — employer's posted jobs
    POST       /api/jobs/{id}/close/              — employer closes job & notifies applicants
    POST       /api/jobs/{id}/apply/              — driver / job seeker applies (with optional CV)
    GET        /api/jobs/{id}/applications/       — employer views applicants for their job
    GET        /api/job-applications/             — applicant's submitted applications
    PATCH      /api/job-applications/{id}/status/ — employer shortlists/accepts/rejects applicant
    POST       /api/job-applications/{id}/withdraw/ — applicant withdraws application
"""
from __future__ import annotations

from datetime import timedelta

from django.db import IntegrityError, transaction
from django.db.models import Count, Q
from django.utils import timezone
from rest_framework import mixins, permissions, serializers, status, viewsets
from rest_framework.decorators import action
from rest_framework.parsers import FormParser, JSONParser, MultiPartParser
from rest_framework.response import Response

from .models import JobApplication, JobPosting, PaymentNotification, User


def _notify(recipient: User, notification_type: str, message: str, link_view: str = "") -> None:
    PaymentNotification.objects.create(
        recipient=recipient,
        notification_type=notification_type,
        message=message,
        link_view=link_view,
    )


class JobPostingSerializer(serializers.ModelSerializer):
    employer_name = serializers.SerializerMethodField()
    category_display = serializers.CharField(source="get_category_display", read_only=True)
    employment_type_display = serializers.CharField(source="get_employment_type_display", read_only=True)
    payment_arrangement_display = serializers.CharField(source="get_payment_arrangement_display", read_only=True)
    status_display = serializers.CharField(source="get_status_display", read_only=True)
    applications_count = serializers.SerializerMethodField()
    has_applied = serializers.SerializerMethodField()
    my_application_status = serializers.SerializerMethodField()

    class Meta:
        model = JobPosting
        fields = [
            "id", "employer", "employer_name", "employer_type", "title", "category",
            "category_display", "description", "required_skills", "workers_needed",
            "location", "employment_type", "employment_type_display", "payment_amount",
            "payment_arrangement", "payment_arrangement_display", "start_date",
            "duration", "application_deadline", "contact_info", "status", "status_display",
            "applications_count", "has_applied", "my_application_status",
            "created_at", "updated_at",
        ]
        read_only_fields = ["id", "employer", "employer_type", "created_at", "updated_at"]

    def get_employer_name(self, obj):
        return obj.employer.get_full_name() or obj.employer.username

    def get_applications_count(self, obj):
        if hasattr(obj, "apps_count"):
            return obj.apps_count
        return obj.applications.count()

    def get_has_applied(self, obj):
        request = self.context.get("request")
        user = getattr(request, "user", None)
        if not user or not user.is_authenticated:
            return False
        return obj.applications.filter(applicant=user).exists()

    def get_my_application_status(self, obj):
        request = self.context.get("request")
        user = getattr(request, "user", None)
        if not user or not user.is_authenticated:
            return None
        app = obj.applications.filter(applicant=user).values_list("status", flat=True).first()
        return app


class JobApplicationSerializer(serializers.ModelSerializer):
    job_title = serializers.CharField(source="job.title", read_only=True)
    job_location = serializers.CharField(source="job.location", read_only=True)
    job_category = serializers.CharField(source="job.get_category_display", read_only=True)
    employer_id = serializers.IntegerField(source="job.employer_id", read_only=True)
    employer_name = serializers.SerializerMethodField()
    status_display = serializers.CharField(source="get_status_display", read_only=True)
    applicant_username = serializers.CharField(source="applicant.username", read_only=True)
    applicant_role = serializers.CharField(source="applicant.role", read_only=True)

    class Meta:
        model = JobApplication
        fields = [
            "id", "job", "job_title", "job_location", "job_category",
            "employer_id", "employer_name", "applicant", "applicant_username",
            "applicant_role", "applicant_name", "phone", "email", "location",
            "experience", "skills", "cover_note", "cv_file", "status",
            "status_display", "employer_notes", "created_at", "updated_at",
        ]
        read_only_fields = [
            "id", "job", "applicant", "status", "employer_notes", "created_at", "updated_at",
        ]

    def get_employer_name(self, obj):
        emp = obj.job.employer
        return emp.get_full_name() or emp.username


class JobPostingViewSet(viewsets.ModelViewSet):
    serializer_class = JobPostingSerializer
    permission_classes = [permissions.IsAuthenticatedOrReadOnly]
    search_fields = ["title", "description", "required_skills", "location"]

    def get_queryset(self):
        qs = (
            JobPosting.objects.select_related("employer")
            .annotate(apps_count=Count("applications"))
            .order_by("-created_at")
        )
        if self.action == "list":
            qs = qs.filter(status=JobPosting.Status.OPEN)
            loc = (self.request.query_params.get("location") or "").strip()
            cat = (self.request.query_params.get("category") or "").strip()
            emp_type = (self.request.query_params.get("employment_type") or "").strip()
            min_pay = (self.request.query_params.get("min_payment") or "").strip()
            date_posted = (self.request.query_params.get("date_posted") or "").strip()
            if loc:
                qs = qs.filter(location__icontains=loc)
            if cat:
                qs = qs.filter(category=cat)
            if emp_type:
                qs = qs.filter(employment_type=emp_type)
            if min_pay:
                try:
                    qs = qs.filter(payment_amount__gte=float(min_pay))
                except ValueError:
                    pass
            if date_posted in {"1", "7", "30"}:
                cutoff = timezone.now() - timedelta(days=int(date_posted))
                qs = qs.filter(created_at__gte=cutoff)
        return qs

    def create(self, request, *args, **kwargs):
        if request.user.role not in {User.Role.FARMER, User.Role.BUYER, User.Role.ADMIN}:
            return Response(
                {"detail": "Only farmers and buyers can advertise jobs."},
                status=status.HTTP_403_FORBIDDEN,
            )
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        job = serializer.save(employer=request.user, employer_type=request.user.role)

        # Notify drivers of new job opportunity
        drivers = User.objects.filter(role=User.Role.DRIVER, is_active=True)[:100]
        PaymentNotification.objects.bulk_create([
            PaymentNotification(
                recipient=drv,
                notification_type="new_job_posted",
                link_view="findajob",
                message=f"New job posted: {job.title} in {job.location} (KSh {job.payment_amount} {job.get_payment_arrangement_display()}).",
            )
            for drv in drivers
        ])
        return Response(self.get_serializer(job).data, status=status.HTTP_201_CREATED)

    def _ensure_owner(self, request, job: JobPosting):
        if job.employer_id != request.user.id and request.user.role != User.Role.ADMIN and not request.user.is_staff:
            return Response(
                {"detail": "You can only manage your own job advertisements."},
                status=status.HTTP_403_FORBIDDEN,
            )
        return None

    def update(self, request, *args, **kwargs):
        job = self.get_object()
        denied = self._ensure_owner(request, job)
        if denied:
            return denied
        return super().update(request, *args, **kwargs)

    def partial_update(self, request, *args, **kwargs):
        job = self.get_object()
        denied = self._ensure_owner(request, job)
        if denied:
            return denied
        return super().partial_update(request, *args, **kwargs)

    def destroy(self, request, *args, **kwargs):
        job = self.get_object()
        denied = self._ensure_owner(request, job)
        if denied:
            return denied
        return super().destroy(request, *args, **kwargs)

    @action(detail=False, methods=["get"], permission_classes=[permissions.IsAuthenticated])
    def mine(self, request):
        qs = (
            JobPosting.objects.filter(employer=request.user)
            .annotate(apps_count=Count("applications"))
            .order_by("-created_at")
        )
        return Response(self.get_serializer(qs, many=True).data)

    @action(detail=True, methods=["post"], permission_classes=[permissions.IsAuthenticated])
    def close(self, request, pk=None):
        job = self.get_object()
        denied = self._ensure_owner(request, job)
        if denied:
            return denied
        job.status = JobPosting.Status.CLOSED
        job.save(update_fields=["status", "updated_at"])
        pending_apps = job.applications.filter(
            status__in=[JobApplication.Status.SUBMITTED, JobApplication.Status.UNDER_REVIEW]
        ).select_related("applicant")
        PaymentNotification.objects.bulk_create([
            PaymentNotification(
                recipient=app.applicant,
                notification_type="job_closed",
                link_view="findajob",
                message=f"The job advertisement '{job.title}' has been closed by the employer.",
            )
            for app in pending_apps
        ])
        return Response(self.get_serializer(job).data)

    @action(
        detail=True,
        methods=["post"],
        permission_classes=[permissions.IsAuthenticated],
        parser_classes=[MultiPartParser, FormParser, JSONParser],
    )
    def apply(self, request, pk=None):
        job = self.get_object()
        if job.status != JobPosting.Status.OPEN:
            return Response(
                {"detail": "This job advertisement is no longer accepting applications."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        if job.employer_id == request.user.id:
            return Response(
                {"detail": "You cannot apply to your own job advertisement."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        if JobApplication.objects.filter(job=job, applicant=request.user).exists():
            return Response(
                {"detail": "You have already applied for this job."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        data = request.data.copy()
        if not data.get("applicant_name"):
            data["applicant_name"] = request.user.get_full_name() or request.user.username
        if not data.get("phone"):
            data["phone"] = request.user.phone or ""
        if not data.get("email"):
            data["email"] = request.user.email or ""
        if not data.get("location"):
            data["location"] = request.user.location or ""

        if not str(data.get("phone", "")).strip():
            return Response(
                {"detail": "Contact phone number is required to apply."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        serializer = JobApplicationSerializer(data=data, context={"request": request})
        serializer.is_valid(raise_exception=True)
        try:
            with transaction.atomic():
                app = serializer.save(job=job, applicant=request.user)
        except IntegrityError:
            return Response(
                {"detail": "You have already applied for this job."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        _notify(
            job.employer,
            "job_application_received",
            f"New application from {app.applicant_name} for '{job.title}'.",
            link_view="myjobs",
        )
        return Response(
            JobApplicationSerializer(app, context={"request": request}).data,
            status=status.HTTP_201_CREATED,
        )

    @action(detail=True, methods=["get"], permission_classes=[permissions.IsAuthenticated])
    def applications(self, request, pk=None):
        job = self.get_object()
        denied = self._ensure_owner(request, job)
        if denied:
            return denied
        apps = job.applications.select_related("applicant").order_by("-created_at")
        return Response(JobApplicationSerializer(apps, many=True, context={"request": request}).data)


class JobApplicationViewSet(mixins.ListModelMixin, mixins.RetrieveModelMixin, viewsets.GenericViewSet):
    serializer_class = JobApplicationSerializer
    permission_classes = [permissions.IsAuthenticated]

    def get_queryset(self):
        user = self.request.user
        return (
            JobApplication.objects.filter(Q(applicant=user) | Q(job__employer=user))
            .select_related("job", "job__employer", "applicant")
            .distinct()
            .order_by("-created_at")
        )

    @action(detail=False, methods=["get"])
    def mine(self, request):
        qs = (
            JobApplication.objects.filter(applicant=request.user)
            .select_related("job", "job__employer")
            .order_by("-created_at")
        )
        return Response(self.get_serializer(qs, many=True).data)

    @action(detail=True, methods=["patch", "post"], url_path="status")
    def update_status(self, request, pk=None):
        app = self.get_object()
        if app.job.employer_id != request.user.id and request.user.role != User.Role.ADMIN:
            return Response(
                {"detail": "Only the employer who posted this job can update application status."},
                status=status.HTTP_403_FORBIDDEN,
            )
        new_status = (request.data.get("status") or "").strip()
        allowed = {
            JobApplication.Status.UNDER_REVIEW,
            JobApplication.Status.SHORTLISTED,
            JobApplication.Status.ACCEPTED,
            JobApplication.Status.REJECTED,
        }
        if new_status not in allowed:
            return Response(
                {"detail": f"Invalid status. Choose from: {', '.join(sorted(allowed))}."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        notes = (request.data.get("employer_notes") or "").strip()
        app.status = new_status
        if notes:
            app.employer_notes = notes
        app.save(update_fields=["status", "employer_notes", "updated_at"])

        _notify(
            app.applicant,
            "job_application_status",
            f"Your application for '{app.job.title}' is now {app.get_status_display()}.",
            link_view="findajob",
        )
        return Response(self.get_serializer(app).data)

    @action(detail=True, methods=["post"])
    def withdraw(self, request, pk=None):
        app = self.get_object()
        if app.applicant_id != request.user.id:
            return Response(
                {"detail": "You can only withdraw your own application."},
                status=status.HTTP_403_FORBIDDEN,
            )
        if app.status == JobApplication.Status.ACCEPTED:
            return Response(
                {"detail": "Accepted applications cannot be withdrawn."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        app.status = JobApplication.Status.WITHDRAWN
        app.save(update_fields=["status", "updated_at"])
        return Response(self.get_serializer(app).data)

"""Forms for driver module."""

from django import forms
from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from datetime import date

from .models import (
    DriverProfile,
    Vehicle,
    TransportRequest,
    DeliveryUpdate,
    DriverReview,
)

User = get_user_model()


class DriverRegistrationForm(forms.ModelForm):
    """Form for driver registration."""

    password = forms.CharField(widget=forms.PasswordInput, label="Password")
    password_confirm = forms.CharField(
        widget=forms.PasswordInput, label="Confirm Password"
    )
    email = forms.EmailField(required=True)
    phone = forms.CharField(max_length=20)
    first_name = forms.CharField(max_length=30, required=False)
    last_name = forms.CharField(max_length=150, required=False)

    class Meta:
        model = User
        fields = ["first_name", "last_name", "email", "phone"]

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["password"].label = "Password"
        self.fields["password_confirm"].label = "Confirm Password"

    def clean(self):
        cleaned_data = super().clean()
        password = cleaned_data.get("password")
        password_confirm = cleaned_data.get("password_confirm")

        if password and password_confirm:
            if password != password_confirm:
                raise ValidationError("Passwords do not match!")

        email = cleaned_data.get("email")
        if email and User.objects.filter(email=email.lower()).exists():
            raise ValidationError("Email already registered!")

        return cleaned_data

    def save(self, commit=True):
        user = super().save(commit=False)
        user.username = self.cleaned_data["email"].lower().split("@")[0] + str(
            User.objects.count()
        )
        user.email = self.cleaned_data["email"].lower()
        user.phone = self.cleaned_data["phone"]
        user.set_password(self.cleaned_data["password"])

        if commit:
            user.save()
        return user


class DriverProfileForm(forms.ModelForm):
    """Form for driver profile details (separate from user)."""

    class Meta:
        model = DriverProfile
        fields = [
            "national_id",
            "driving_license_number",
            "driving_license_expiry",
            "experience_years",
            "county",
            "town",
            "areas_served",
            "emergency_contact",
            "emergency_contact_phone",
        ]
        widgets = {
            "driving_license_expiry": forms.DateInput(attrs={"type": "date"}),
            "areas_served": forms.Textarea(attrs={"rows": 3}),
        }

    def clean_driving_license_expiry(self):
        expiry = self.cleaned_data.get("driving_license_expiry")
        if expiry and expiry < date.today():
            raise ValidationError("Driving license has expired!")
        return expiry

    def clean_experience_years(self):
        exp = self.cleaned_data.get("experience_years")
        if exp and exp < 0:
            raise ValidationError("Experience years cannot be negative!")
        return exp


class DriverProfileUpdateForm(forms.ModelForm):
    """Form for updating driver profile."""

    class Meta:
        model = DriverProfile
        fields = [
            "county",
            "town",
            "areas_served",
            "emergency_contact",
            "emergency_contact_phone",
            "experience_years",
        ]
        widgets = {
            "areas_served": forms.Textarea(attrs={"rows": 3}),
        }


class VehicleForm(forms.ModelForm):
    """Form for vehicle creation and updates."""

    class Meta:
        model = Vehicle
        fields = [
            "registration_number",
            "vehicle_type",
            "make_model",
            "year",
            "max_capacity_kg",
            "photo",
            "insurance_status",
            "insurance_expiry",
            "inspection_status",
            "availability_status",
        ]
        widgets = {
            "insurance_expiry": forms.DateInput(attrs={"type": "date"}),
            "year": forms.NumberInput(attrs={"type": "number"}),
            "max_capacity_kg": forms.NumberInput(attrs={"type": "number"}),
        }

    def clean_registration_number(self):
        registration = self.cleaned_data.get("registration_number")
        if registration:
            existing = Vehicle.objects.filter(
                registration_number=registration
            ).exclude(pk=self.instance.pk)
            if existing.exists():
                raise ValidationError("Vehicle with this registration already exists!")
        return registration

    def clean_year(self):
        year = self.cleaned_data.get("year")
        if year and year > date.today().year:
            raise ValidationError("Year cannot be in the future!")
        return year


class TransportRequestForm(forms.ModelForm):
    """Form for requesting transport."""

    class Meta:
        model = TransportRequest
        fields = [
            "product",
            "quantity_kg",
            "estimated_weight_kg",
            "pickup_location",
            "pickup_town",
            "destination",
            "destination_town",
            "preferred_pickup_date",
            "preferred_pickup_time",
            "delivery_deadline",
            "special_instructions",
            "proposed_transport_fee",
        ]
        widgets = {
            "preferred_pickup_date": forms.DateInput(attrs={"type": "date"}),
            "preferred_pickup_time": forms.TimeInput(attrs={"type": "time"}),
            "delivery_deadline": forms.DateInput(attrs={"type": "date"}),
            "special_instructions": forms.Textarea(attrs={"rows": 3}),
            "quantity_kg": forms.NumberInput(attrs={"type": "number"}),
            "estimated_weight_kg": forms.NumberInput(attrs={"type": "number"}),
            "proposed_transport_fee": forms.NumberInput(
                attrs={"type": "number", "step": "0.01"}
            ),
        }

    def clean(self):
        cleaned_data = super().clean()
        pickup_date = cleaned_data.get("preferred_pickup_date")
        delivery_date = cleaned_data.get("delivery_deadline")

        if pickup_date and delivery_date:
            if delivery_date < pickup_date:
                raise ValidationError(
                    "Delivery deadline must be after pickup date!"
                )

        return cleaned_data


class DeliveryUpdateForm(forms.ModelForm):
    """Form for delivery status updates."""

    class Meta:
        model = DeliveryUpdate
        fields = ["update_type", "notes"]
        widgets = {
            "notes": forms.Textarea(attrs={"rows": 3}),
        }


class DriverReviewForm(forms.ModelForm):
    """Form for submitting driver reviews."""

    class Meta:
        model = DriverReview
        fields = ["rating", "review_text"]
        widgets = {
            "rating": forms.RadioSelect(
                choices=[(i, f"{i} Star{'s' if i > 1 else ''}") for i in range(1, 6)]
            ),
            "review_text": forms.Textarea(attrs={"rows": 3, "placeholder": "Share your experience with this driver..."}),
        }

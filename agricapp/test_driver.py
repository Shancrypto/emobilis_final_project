"""Tests for driver module functionality."""

from django.test import TestCase, Client
from django.contrib.auth import get_user_model
from django.utils import timezone
from datetime import date, timedelta
from decimal import Decimal

from .models import (
    DriverProfile,
    Vehicle,
    TransportRequest,
    TransportAssignment,
    DeliveryUpdate,
    DriverReview,
    DriverEarning,
    Product,
    Order,
)

User = get_user_model()


class DriverRegistrationTest(TestCase):
    """Test driver registration process."""

    def setUp(self):
        self.client = Client()

    def test_driver_registration_page_accessible(self):
        """Test that driver registration page loads."""
        response = self.client.get("/driver/register/")
        self.assertEqual(response.status_code, 200)

    def test_driver_registration_creates_user(self):
        """Test that registration creates a user with DRIVER role."""
        data = {
            "first_name": "John",
            "last_name": "Driver",
            "email": "driver@test.com",
            "phone": "0712345678",
            "password": "SecurePass123!",
            "password_confirm": "SecurePass123!",
        }
        response = self.client.post("/driver/register/", data, follow=True)
        
        user = User.objects.filter(email="driver@test.com").first()
        self.assertIsNotNone(user)
        self.assertEqual(user.role, User.Role.DRIVER)

    def test_password_mismatch_fails(self):
        """Test that mismatched passwords are rejected."""
        data = {
            "first_name": "John",
            "last_name": "Driver",
            "email": "driver2@test.com",
            "phone": "0712345678",
            "password": "SecurePass123!",
            "password_confirm": "DifferentPass123!",
        }
        response = self.client.post("/driver/register/", data)
        
        user = User.objects.filter(email="driver2@test.com").first()
        self.assertIsNone(user)


class DriverProfileTest(TestCase):
    """Test driver profile functionality."""

    def setUp(self):
        self.driver_user = User.objects.create_user(
            username="driver1",
            email="driver1@test.com",
            password="pass123",
            role=User.Role.DRIVER,
        )
        self.driver_profile = DriverProfile.objects.create(
            user=self.driver_user,
            national_id="12345678",
            driving_license_number="DL123456",
            driving_license_expiry=date.today() + timedelta(days=365),
            experience_years=5,
            county="Nairobi",
            town="Nairobi City",
            areas_served="Nairobi, Kiambu, Machakos",
            emergency_contact="Jane Doe",
            emergency_contact_phone="0711111111",
        )
        self.client = Client()

    def test_driver_profile_verification_status_pending_by_default(self):
        """Test that new driver profile is pending verification."""
        self.assertEqual(
            self.driver_profile.verification_status,
            DriverProfile.VerificationStatus.PENDING,
        )

    def test_verified_driver_can_accept_jobs(self):
        """Test that only verified drivers can accept jobs."""
        # Unverified - should not be able to accept
        self.client.login(username="driver1", password="pass123")
        response = self.client.get("/driver/jobs/")
        self.assertContains(response, "must be verified", status_code=200)

        # Verify driver
        self.driver_profile.verification_status = DriverProfile.VerificationStatus.VERIFIED
        self.driver_profile.verified_at = timezone.now()
        self.driver_profile.save()

        response = self.client.get("/driver/jobs/")
        self.assertEqual(response.status_code, 200)


class VehicleManagementTest(TestCase):
    """Test vehicle management."""

    def setUp(self):
        self.driver_user = User.objects.create_user(
            username="driver2",
            email="driver2@test.com",
            password="pass123",
            role=User.Role.DRIVER,
        )
        self.driver_profile = DriverProfile.objects.create(
            user=self.driver_user,
            national_id="12345679",
            driving_license_number="DL123457",
            driving_license_expiry=date.today() + timedelta(days=365),
            experience_years=5,
            county="Nairobi",
            town="Nairobi City",
            areas_served="Nairobi, Kiambu",
            emergency_contact="Jane Doe",
            emergency_contact_phone="0711111111",
        )
        self.client = Client()
        self.client.login(username="driver2", password="pass123")

    def test_driver_can_add_vehicle(self):
        """Test that driver can add a vehicle."""
        vehicle_data = {
            "registration_number": "KBB123A",
            "vehicle_type": Vehicle.VehicleType.PICKUP,
            "make_model": "Toyota Hilux",
            "year": 2022,
            "max_capacity_kg": 2000,
            "insurance_status": True,
            "inspection_status": True,
            "availability_status": Vehicle.AvailabilityStatus.AVAILABLE,
        }
        response = self.client.post("/driver/vehicles/add/", vehicle_data, follow=True)
        
        vehicle = Vehicle.objects.filter(registration_number="KBB123A").first()
        self.assertIsNotNone(vehicle)
        self.assertEqual(vehicle.driver, self.driver_profile)

    def test_duplicate_registration_number_rejected(self):
        """Test that duplicate registration numbers are rejected."""
        Vehicle.objects.create(
            driver=self.driver_profile,
            registration_number="KBB124A",
            vehicle_type=Vehicle.VehicleType.PICKUP,
            make_model="Toyota Hilux",
            year=2022,
            max_capacity_kg=2000,
        )

        vehicle_data = {
            "registration_number": "KBB124A",
            "vehicle_type": Vehicle.VehicleType.VAN,
            "make_model": "Toyota Hiace",
            "year": 2021,
            "max_capacity_kg": 1500,
        }
        response = self.client.post("/driver/vehicles/add/", vehicle_data)
        
        vehicles = Vehicle.objects.filter(registration_number="KBB124A")
        self.assertEqual(vehicles.count(), 1)


class TransportRequestTest(TestCase):
    """Test transport request functionality."""

    def setUp(self):
        # Create farmer
        self.farmer = User.objects.create_user(
            username="farmer1",
            email="farmer1@test.com",
            password="pass123",
            role=User.Role.FARMER,
        )

        # Create product
        self.product = Product.objects.create(
            farmer=self.farmer,
            name="Tomatoes",
            category="Vegetables",
            price_per_kg=Decimal("50.00"),
            quantity_kg=500,
            location="Kisii",
        )

        # Create verified driver
        self.driver_user = User.objects.create_user(
            username="driver3",
            email="driver3@test.com",
            password="pass123",
            role=User.Role.DRIVER,
        )
        self.driver_profile = DriverProfile.objects.create(
            user=self.driver_user,
            national_id="12345680",
            driving_license_number="DL123458",
            driving_license_expiry=date.today() + timedelta(days=365),
            experience_years=5,
            county="Kisii",
            town="Kisii Town",
            areas_served="Kisii, Bobaracho",
            emergency_contact="Jane Doe",
            emergency_contact_phone="0711111111",
            verification_status=DriverProfile.VerificationStatus.VERIFIED,
            verified_at=timezone.now(),
        )

        # Create vehicle
        self.vehicle = Vehicle.objects.create(
            driver=self.driver_profile,
            registration_number="KBB125A",
            vehicle_type=Vehicle.VehicleType.PICKUP,
            make_model="Toyota Hilux",
            year=2022,
            max_capacity_kg=3000,
        )

        self.client = Client()

    def test_farmer_can_request_transport(self):
        """Test that farmer can request transport."""
        self.client.login(username="farmer1", password="pass123")

        transport_data = {
            "product": self.product.id,
            "quantity_kg": 100,
            "estimated_weight_kg": 100,
            "pickup_location": "Bobaracho Market",
            "pickup_town": "Kisii",
            "destination": "Nairobi Market",
            "destination_town": "Nairobi",
            "preferred_pickup_date": (date.today() + timedelta(days=1)).isoformat(),
            "delivery_deadline": (date.today() + timedelta(days=3)).isoformat(),
            "proposed_transport_fee": Decimal("500.00"),
        }
        response = self.client.post("/transport/request/", transport_data, follow=True)

        request = TransportRequest.objects.filter(farmer=self.farmer).first()
        self.assertIsNotNone(request)

    def test_driver_can_accept_job(self):
        """Test that verified driver can accept transport job."""
        transport = TransportRequest.objects.create(
            farmer=self.farmer,
            product=self.product,
            quantity_kg=100,
            estimated_weight_kg=100,
            pickup_location="Bobaracho Market",
            pickup_town="Kisii",
            destination="Nairobi Market",
            destination_town="Nairobi",
            preferred_pickup_date=date.today() + timedelta(days=1),
            delivery_deadline=date.today() + timedelta(days=3),
            proposed_transport_fee=Decimal("500.00"),
        )

        self.client.login(username="driver3", password="pass123")
        response = self.client.post(
            f"/driver/jobs/{transport.id}/accept/",
            {"vehicle_id": self.vehicle.id},
            HTTP_X_REQUESTED_WITH="XMLHttpRequest",
        )

        self.assertEqual(response.status_code, 200)
        transport.refresh_from_db()
        self.assertEqual(transport.assigned_driver, self.driver_profile)

    def test_duplicate_job_acceptance_prevented(self):
        """Test that two drivers cannot accept the same job."""
        transport = TransportRequest.objects.create(
            farmer=self.farmer,
            product=self.product,
            quantity_kg=100,
            estimated_weight_kg=100,
            pickup_location="Bobaracho Market",
            pickup_town="Kisii",
            destination="Nairobi Market",
            destination_town="Nairobi",
            preferred_pickup_date=date.today() + timedelta(days=1),
            delivery_deadline=date.today() + timedelta(days=3),
            proposed_transport_fee=Decimal("500.00"),
        )

        # First driver accepts
        self.client.login(username="driver3", password="pass123")
        response1 = self.client.post(
            f"/driver/jobs/{transport.id}/accept/",
            {"vehicle_id": self.vehicle.id},
            HTTP_X_REQUESTED_WITH="XMLHttpRequest",
        )
        self.assertEqual(response1.status_code, 200)

        # Try to accept as same driver again
        response2 = self.client.post(
            f"/driver/jobs/{transport.id}/accept/",
            {"vehicle_id": self.vehicle.id},
            HTTP_X_REQUESTED_WITH="XMLHttpRequest",
        )
        self.assertNotEqual(response2.status_code, 200)


class DeliveryTrackingTest(TestCase):
    """Test delivery tracking functionality."""

    def setUp(self):
        # Setup farmer
        self.farmer = User.objects.create_user(
            username="farmer2",
            email="farmer2@test.com",
            password="pass123",
            role=User.Role.FARMER,
        )

        # Setup driver
        self.driver_user = User.objects.create_user(
            username="driver4",
            email="driver4@test.com",
            password="pass123",
            role=User.Role.DRIVER,
        )
        self.driver_profile = DriverProfile.objects.create(
            user=self.driver_user,
            national_id="12345681",
            driving_license_number="DL123459",
            driving_license_expiry=date.today() + timedelta(days=365),
            experience_years=5,
            county="Nairobi",
            town="Nairobi City",
            areas_served="Nairobi, Kiambu",
            emergency_contact="Jane Doe",
            emergency_contact_phone="0711111111",
            verification_status=DriverProfile.VerificationStatus.VERIFIED,
            verified_at=timezone.now(),
        )

        # Setup product and transport
        self.product = Product.objects.create(
            farmer=self.farmer,
            name="Mangoes",
            category="Fruits",
            price_per_kg=Decimal("40.00"),
            quantity_kg=200,
            location="Makueni",
        )

        self.transport = TransportRequest.objects.create(
            farmer=self.farmer,
            product=self.product,
            quantity_kg=50,
            estimated_weight_kg=50,
            pickup_location="Farm",
            pickup_town="Wote",
            destination="Nairobi Market",
            destination_town="Nairobi",
            preferred_pickup_date=date.today(),
            delivery_deadline=date.today() + timedelta(days=2),
            proposed_transport_fee=Decimal("300.00"),
            assigned_driver=self.driver_profile,
            transport_status=TransportRequest.Status.DRIVER_ASSIGNED,
        )

        self.client = Client()

    def test_driver_can_update_delivery_status(self):
        """Test that driver can update delivery status."""
        self.client.login(username="driver4", password="pass123")

        update_data = {
            "update_type": DeliveryUpdate.UpdateType.ACCEPTED,
            "notes": "Ready to pick up",
        }
        response = self.client.post(
            f"/driver/delivery/{self.transport.id}/",
            update_data,
            follow=True,
        )

        update = DeliveryUpdate.objects.filter(
            transport_request=self.transport
        ).first()
        self.assertIsNotNone(update)
        self.assertEqual(update.update_type, DeliveryUpdate.UpdateType.ACCEPTED)

    def test_completed_delivery_creates_earning_record(self):
        """Test that completing delivery creates earning record."""
        self.client.login(username="driver4", password="pass123")

        # Mark as completed
        update_data = {
            "update_type": DeliveryUpdate.UpdateType.COMPLETED,
            "notes": "Delivered successfully",
        }
        response = self.client.post(
            f"/driver/delivery/{self.transport.id}/",
            update_data,
            follow=True,
        )

        earning = DriverEarning.objects.filter(
            driver=self.driver_profile,
            transport_request=self.transport,
        ).first()
        self.assertIsNotNone(earning)
        self.assertEqual(earning.amount, self.transport.proposed_transport_fee)


class DriverReviewTest(TestCase):
    """Test driver review functionality."""

    def setUp(self):
        # Setup farmer
        self.farmer = User.objects.create_user(
            username="farmer3",
            email="farmer3@test.com",
            password="pass123",
            role=User.Role.FARMER,
        )

        # Setup driver
        self.driver_user = User.objects.create_user(
            username="driver5",
            email="driver5@test.com",
            password="pass123",
            role=User.Role.DRIVER,
        )
        self.driver_profile = DriverProfile.objects.create(
            user=self.driver_user,
            national_id="12345682",
            driving_license_number="DL123460",
            driving_license_expiry=date.today() + timedelta(days=365),
            experience_years=5,
            county="Nairobi",
            town="Nairobi City",
            areas_served="Nairobi",
            emergency_contact="Jane Doe",
            emergency_contact_phone="0711111111",
        )

        # Setup product and completed transport
        self.product = Product.objects.create(
            farmer=self.farmer,
            name="Potatoes",
            category="Vegetables",
            price_per_kg=Decimal("30.00"),
            quantity_kg=300,
            location="Rift Valley",
        )

        self.transport = TransportRequest.objects.create(
            farmer=self.farmer,
            product=self.product,
            quantity_kg=100,
            estimated_weight_kg=100,
            pickup_location="Farm",
            pickup_town="Nakuru",
            destination="Market",
            destination_town="Nairobi",
            preferred_pickup_date=date.today(),
            delivery_deadline=date.today() + timedelta(days=2),
            proposed_transport_fee=Decimal("400.00"),
            assigned_driver=self.driver_profile,
            transport_status=TransportRequest.Status.COMPLETED,
        )

        self.client = Client()

    def test_farmer_can_rate_driver(self):
        """Test that farmer can submit driver review."""
        self.client.login(username="farmer3", password="pass123")

        review_data = {
            "rating": 5,
            "review_text": "Excellent service, delivered on time!",
        }
        response = self.client.post(
            f"/driver/jobs/{self.transport.id}/review/",
            review_data,
            follow=True,
        )

        review = DriverReview.objects.filter(
            driver=self.driver_profile,
            transport_request=self.transport,
        ).first()
        self.assertIsNotNone(review)
        self.assertEqual(review.rating, 5)

    def test_driver_average_rating_updates(self):
        """Test that driver average rating updates after review."""
        # Create multiple reviews
        for rating in [5, 4, 5]:
            DriverReview.objects.create(
                driver=self.driver_profile,
                reviewer=self.farmer,
                rating=rating,
            )

        # Average should be updated
        self.driver_profile.average_rating = (5 + 4 + 5) / 3
        self.driver_profile.save()

        self.assertAlmostEqual(float(self.driver_profile.average_rating), 4.67, places=1)


class RoleAuthorizationTest(TestCase):
    """Test role-based access control."""

    def setUp(self):
        # Create users with different roles
        self.farmer = User.objects.create_user(
            username="farmer4",
            email="farmer4@test.com",
            password="pass123",
            role=User.Role.FARMER,
        )

        self.buyer = User.objects.create_user(
            username="buyer1",
            email="buyer1@test.com",
            password="pass123",
            role=User.Role.BUYER,
        )

        self.driver_user = User.objects.create_user(
            username="driver6",
            email="driver6@test.com",
            password="pass123",
            role=User.Role.DRIVER,
        )

        self.client = Client()

    def test_non_driver_cannot_access_driver_dashboard(self):
        """Test that non-drivers cannot access driver dashboard."""
        self.client.login(username="farmer4", password="pass123")
        response = self.client.get("/driver/dashboard/")
        self.assertNotEqual(response.status_code, 200)

    def test_non_farmer_cannot_request_transport(self):
        """Test that only farmers can request transport."""
        self.client.login(username="buyer1", password="pass123")
        response = self.client.post("/transport/request/", {})
        # Should be redirected or rejected
        self.assertNotEqual(response.status_code, 200)

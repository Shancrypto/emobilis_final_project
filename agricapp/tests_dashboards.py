from datetime import date, timedelta
from decimal import Decimal

from django.test import TestCase
from rest_framework.test import APIClient

from agricapp.models import (
    DriverEarning,
    DriverProfile,
    JobApplication,
    JobPosting,
    Message,
    Order,
    PaymentNotification,
    Product,
    TransportRequest,
    User,
    Vehicle,
)


class SmartAgricFullDashboardTests(TestCase):
    def setUp(self):
        self.farmer = User.objects.create_user(
            username="farmer_alice",
            email="alice@smartagric.test",
            password="Password123!",
            role=User.Role.FARMER,
            phone="254700111222",
            location="Kiambu",
            is_verified=True,
        )
        self.buyer = User.objects.create_user(
            username="buyer_bob",
            email="bob@smartagric.test",
            password="Password123!",
            role=User.Role.BUYER,
            phone="254711222333",
            location="Nairobi",
        )
        self.driver_user = User.objects.create_user(
            username="driver_charlie",
            email="charlie@smartagric.test",
            password="Password123!",
            role=User.Role.DRIVER,
            phone="254722333444",
            location="Kiambu",
            is_verified=True,
        )
        self.driver_profile = DriverProfile.objects.create(
            user=self.driver_user,
            national_id="12345678",
            driving_license_number="DL-998877",
            driving_license_class="BCE",
            driving_license_expiry=date.today() + timedelta(days=365),
            experience_years=4,
            county="Kiambu",
            town="Thika",
            areas_served="Kiambu, Nairobi, Nakuru",
            emergency_contact="Jane Doe",
            emergency_contact_phone="254700999888",
            verification_status=DriverProfile.VerificationStatus.VERIFIED,
            is_available=True,
        )
        self.outsider = User.objects.create_user(
            username="outsider_eve",
            email="eve@smartagric.test",
            password="Password123!",
            role=User.Role.BUYER,
            phone="254733444555",
        )
        self.product = Product.objects.create(
            farmer=self.farmer,
            name="Organic Kale",
            category="Vegetables",
            price_per_kg=Decimal("60.00"),
            quantity_kg=100,
            location="Kiambu",
            is_approved=True,
        )

    def _auth(self, user):
        c = APIClient()
        c.force_authenticate(user=user)
        return c

    def test_farmer_product_crud_and_analytics(self):
        farmer_api = self._auth(self.farmer)
        # Create
        res = farmer_api.post(
            "/api/products/",
            {
                "name": "Fresh Avocados",
                "category": "Fruits",
                "price_per_kg": "120.00",
                "quantity_kg": 40,
                "location": "Muranga",
            },
            format="json",
        )
        self.assertEqual(res.status_code, 201)
        pid = res.data["id"]

        # Edit
        upd = farmer_api.patch(f"/api/products/{pid}/", {"price_per_kg": "135.00", "status": "inactive"}, format="json")
        self.assertEqual(upd.status_code, 200)
        self.assertEqual(upd.data["status"], "inactive")

        # Summary & Analytics
        summary = farmer_api.get("/api/dashboard/summary/")
        self.assertEqual(summary.status_code, 200)
        self.assertEqual(summary.data["total_products"], 2)
        self.assertEqual(summary.data["active_products"], 1)

        analytics = farmer_api.get("/api/analytics/sales/")
        self.assertEqual(analytics.status_code, 200)
        self.assertIn("best_selling_products", analytics.data)
        self.assertIn("recent_transactions", analytics.data)

        # Delete
        d_res = farmer_api.delete(f"/api/products/{pid}/")
        self.assertEqual(d_res.status_code, 204)

    def test_buyer_farmer_messaging_conversations_and_isolation(self):
        buyer_api = self._auth(self.buyer)
        farmer_api = self._auth(self.farmer)
        outsider_api = self._auth(self.outsider)

        # Buyer sends message to Farmer
        m1 = buyer_api.post(
            "/api/messages/",
            {"recipient": self.farmer.id, "product": self.product.id, "body": "Is the kale fresh?"},
            format="json",
        )
        self.assertEqual(m1.status_code, 201)
        self.assertTrue(
            PaymentNotification.objects.filter(recipient=self.farmer, notification_type="new_message").exists()
        )

        # Farmer sees conversation & replies
        convs = farmer_api.get("/api/messages/conversations/")
        self.assertEqual(convs.status_code, 200)
        self.assertEqual(len(convs.data), 1)
        self.assertEqual(convs.data[0]["unread_count"], 1)

        reply = farmer_api.post(
            "/api/messages/",
            {"recipient": self.buyer.id, "product": self.product.id, "body": "Yes, harvested this morning!"},
            format="json",
        )
        self.assertEqual(reply.status_code, 201)

        # Mark thread read
        mr = farmer_api.post(
            "/api/messages/mark-thread-read/",
            {"other_user_id": self.buyer.id, "product": self.product.id},
            format="json",
        )
        self.assertEqual(mr.status_code, 200)
        self.assertEqual(mr.data["marked_read"], 1)

        # Buyer sees reply
        buyer_convs = buyer_api.get("/api/messages/conversations/")
        self.assertEqual(len(buyer_convs.data[0]["messages"]), 2)

        # Outsider cannot read or mark someone else's message
        self.assertEqual(outsider_api.get(f"/api/messages/{m1.data['id']}/").status_code, 404)
        self.assertEqual(outsider_api.patch(f"/api/messages/{m1.data['id']}/", {"is_read": True}, format="json").status_code, 404)

    def test_driver_vehicles_profile_find_driver_and_delivery_flow(self):
        driver_api = self._auth(self.driver_user)
        buyer_api = self._auth(self.buyer)

        # Validation: bad reg number rejected
        bad_v = driver_api.post(
            "/api/driver/vehicles/",
            {"registration_number": "A", "vehicle_type": "tuktuk", "make_model": "Bajaj", "year": 2022, "max_capacity_kg": 300},
            format="json",
        )
        self.assertEqual(bad_v.status_code, 400)

        # Add valid Tuk-tuk & Small Truck
        v1 = driver_api.post(
            "/api/driver/vehicles/",
            {
                "registration_number": "KDA 456B",
                "vehicle_type": "small_truck",
                "make_model": "Isuzu NQR",
                "year": 2021,
                "max_capacity_kg": 3000,
                "insurance_status": True,
                "inspection_status": True,
            },
            format="json",
        )
        self.assertEqual(v1.status_code, 201)
        vid = v1.data["id"]

        # Edit vehicle
        v_edit = driver_api.patch(f"/api/driver/vehicles/{vid}/", {"max_capacity_kg": 3500}, format="json")
        self.assertEqual(v_edit.status_code, 200)
        self.assertEqual(v_edit.data["max_capacity_kg"], 3500)

        # Update driver profile & availability
        prof_upd = driver_api.patch(
            "/api/driver/profile/",
            {"town": "Ruiru", "is_available": True},
            format="json",
        )
        self.assertEqual(prof_upd.status_code, 200)
        self.assertEqual(prof_upd.data["town"], "Ruiru")

        # Buyer Find a Driver
        find_res = buyer_api.get("/api/drivers/?location=Kiambu&vehicle_type=small_truck")
        self.assertEqual(find_res.status_code, 200)
        results = find_res.data.get("results", find_res.data)
        self.assertEqual(len(results), 1)
        self.assertEqual(results[0]["id"], self.driver_profile.id)

        # Buyer requests delivery
        tr_res = buyer_api.post(
            "/api/transport-requests/",
            {
                "cargo_description": "50kg Kale",
                "quantity_kg": 50,
                "pickup_location": "Kiambu Town",
                "destination": "Westlands, Nairobi",
                "proposed_transport_fee": 600,
                "preferred_driver": self.driver_profile.id,
                "preferred_vehicle": vid,
            },
            format="json",
        )
        self.assertEqual(tr_res.status_code, 201)
        tr_id = tr_res.data["id"]

        # Driver accepts & advances delivery to delivered
        acc = driver_api.post(f"/api/transport/{tr_id}/accept/")
        self.assertEqual(acc.status_code, 200)

        for st in ("picked_up", "in_transit", "delivered"):
            st_res = driver_api.patch(f"/api/transport/{tr_id}/status/", {"status": st}, format="json")
            self.assertEqual(st_res.status_code, 200)

        self.assertTrue(DriverEarning.objects.filter(transport_request_id=tr_id, amount=Decimal("600.00")).exists())
        self.assertTrue(
            PaymentNotification.objects.filter(recipient=self.buyer, notification_type="delivery_update").exists()
        )

    def test_smart_agric_jobs_posting_applications_and_permissions(self):
        farmer_api = self._auth(self.farmer)
        driver_api = self._auth(self.driver_user)
        outsider_api = self._auth(self.outsider)

        # Driver cannot post a job
        denied = driver_api.post(
            "/api/jobs/",
            {"title": "Driver Job", "description": "Test", "location": "Nairobi", "contact_info": "0700000000"},
            format="json",
        )
        self.assertEqual(denied.status_code, 403)

        # Farmer posts a job
        job_res = farmer_api.post(
            "/api/jobs/",
            {
                "title": "Farm Produce Delivery Driver",
                "category": "delivery_driver",
                "description": "Deliver fresh vegetables from Kiambu to Nairobi.",
                "required_skills": "Valid BCE driving licence",
                "workers_needed": 2,
                "location": "Kiambu",
                "employment_type": "contract",
                "payment_amount": "1500.00",
                "payment_arrangement": "per_day",
                "contact_info": "254700111222",
            },
            format="json",
        )
        self.assertEqual(job_res.status_code, 201)
        jid = job_res.data["id"]

        # Outsider cannot edit farmer's job
        self.assertEqual(outsider_api.patch(f"/api/jobs/{jid}/", {"title": "Hacked"}, format="json").status_code, 403)

        # Driver finds and filters job
        search = driver_api.get("/api/jobs/?location=Kiambu&category=delivery_driver")
        self.assertEqual(search.status_code, 200)
        jobs_list = search.data.get("results", search.data)
        self.assertEqual(len(jobs_list), 1)

        # Driver applies
        app_res = driver_api.post(
            f"/api/jobs/{jid}/apply/",
            {"applicant_name": "Charlie Driver", "phone": "254722333444", "skills": "BCE Licence", "experience": "4 years"},
            format="json",
        )
        self.assertEqual(app_res.status_code, 201)
        aid = app_res.data["id"]

        # Duplicate application blocked
        dup = driver_api.post(
            f"/api/jobs/{jid}/apply/",
            {"applicant_name": "Charlie Driver", "phone": "254722333444"},
            format="json",
        )
        self.assertEqual(dup.status_code, 400)

        # Farmer shortlists & accepts applicant
        shortlist = farmer_api.patch(f"/api/job-applications/{aid}/status/", {"status": "shortlisted"}, format="json")
        self.assertEqual(shortlist.status_code, 200)
        accept = farmer_api.patch(f"/api/job-applications/{aid}/status/", {"status": "accepted"}, format="json")
        self.assertEqual(accept.status_code, 200)
        self.assertTrue(
            PaymentNotification.objects.filter(recipient=self.driver_user, notification_type="job_application_status").exists()
        )
        # Farmer closes job
        close_res = farmer_api.post(f"/api/jobs/{jid}/close/")
        self.assertEqual(close_res.status_code, 200)
        self.assertEqual(close_res.data["status"], "closed")

    def test_buyer_cancel_unpaid_order_restores_stock(self):
        buyer_api = self._auth(self.buyer)
        checkout = buyer_api.post(
            "/api/orders/checkout/",
            {"items": [{"product": self.product.id, "quantity_kg": 10}], "delivery_address": "Nairobi"},
            format="json",
        )
        self.assertEqual(checkout.status_code, 201)
        oid = checkout.data["orders"][0]["id"]
        self.product.refresh_from_db()
        self.assertEqual(self.product.quantity_kg, 90)

        cancel_res = buyer_api.post(f"/api/orders/{oid}/cancel/")
        self.assertEqual(cancel_res.status_code, 200)
        self.assertEqual(cancel_res.data["status"], "cancelled")
        self.product.refresh_from_db()
        self.assertEqual(self.product.quantity_kg, 100)

from decimal import Decimal
from datetime import timedelta
from unittest.mock import patch

from django.conf import settings
from django.test import TestCase, override_settings
from django.utils import timezone
from rest_framework.test import APIClient

from agricapp.models import (
    Order,
    OrderApprovalAudit,
    Payment,
    PaymentNotification,
    Product,
    User,
)
from agricapp.services import mpesa, payments


class MpesaPaymentWorkflowTests(TestCase):
    def setUp(self):
        self.admin = User.objects.create_user(
            username="admin_user",
            email="admin@smartagric.test",
            password="Password123!",
            role=User.Role.ADMIN,
            is_staff=True,
            phone="254700000001",
        )
        self.farmer = User.objects.create_user(
            username="farmer_jane",
            email="farmer@smartagric.test",
            password="Password123!",
            role=User.Role.FARMER,
            phone="254700000002",
            is_verified=True,
        )
        self.buyer = User.objects.create_user(
            username="buyer_john",
            email="buyer@smartagric.test",
            password="Password123!",
            role=User.Role.BUYER,
            phone="254712345678",
            location="Nairobi",
        )
        self.other_buyer = User.objects.create_user(
            username="buyer_mary",
            email="mary@smartagric.test",
            password="Password123!",
            role=User.Role.BUYER,
            phone="254799999999",
        )
        self.tomatoes = Product.objects.create(
            farmer=self.farmer,
            name="Fresh Tomatoes",
            category="Vegetables",
            price_per_kg=Decimal("100.00"),
            quantity_kg=50,
            location="Kiambu",
            is_approved=True,
        )
        self.maize = Product.objects.create(
            farmer=self.farmer,
            name="Dry Maize",
            category="Grains",
            price_per_kg=Decimal("80.00"),
            quantity_kg=100,
            location="Nakuru",
            is_approved=True,
        )
        self.client = APIClient()

    def _auth(self, user):
        c = APIClient()
        c.force_authenticate(user=user)
        return c

    def _create_order(self, qty=5, buyer=None):
        buyer = buyer or self.buyer
        return Order.objects.create(
            buyer=buyer,
            product=self.tomatoes,
            quantity_kg=qty,
            total_price=self.tomatoes.price_per_kg * qty,
            delivery_fee=Decimal(settings.DELIVERY_FEE_KSH),
            delivery_address="Westlands, Nairobi",
        )

    # ------------------------------------------------------------------
    # Section A & B: Configuration, shortcode compatibility, simulate guard
    # ------------------------------------------------------------------
    @override_settings(
        DEBUG=True,
        MPESA_ENVIRONMENT="sandbox",
        MPESA_SHORTCODE="174379",
        MPESA_TRANSACTION_TYPE="CustomerBuyGoodsOnline",
        MPESA_CONSUMER_KEY="key",
        MPESA_CONSUMER_SECRET="secret",
        MPESA_PASSKEY="passkey",
        MPESA_CALLBACK_URL="https://example.ngrok-free.app/api/payments/mpesa/callback/",
    )
    def test_sandbox_shortcode_174379_rejected_for_buy_goods(self):
        missing = mpesa.required_settings()
        self.assertTrue(any("174379" in m for m in missing))

    @override_settings(
        DEBUG=True,
        MPESA_ENVIRONMENT="production",
        MPESA_SHORTCODE="174379",
        MPESA_TRANSACTION_TYPE="CustomerPayBillOnline",
        MPESA_CONSUMER_KEY="key",
        MPESA_CONSUMER_SECRET="secret",
        MPESA_PASSKEY="passkey",
        MPESA_CALLBACK_URL="https://smartagric.co.ke/api/payments/mpesa/callback/",
    )
    def test_sandbox_shortcode_174379_rejected_in_production(self):
        missing = mpesa.required_settings()
        self.assertTrue(any("production" in m for m in missing))

    @override_settings(
        DEBUG=True,
        MPESA_ENVIRONMENT="sandbox",
        MPESA_SHORTCODE="174379",
        MPESA_TRANSACTION_TYPE="CustomerPayBillOnline",
        MPESA_CONSUMER_KEY="key",
        MPESA_CONSUMER_SECRET="secret",
        MPESA_PASSKEY="passkey",
        MPESA_CALLBACK_URL="http://localhost:8000/api/payments/mpesa/callback/",
    )
    def test_localhost_callback_url_rejected(self):
        missing = mpesa.required_settings()
        self.assertTrue(any("MPESA_CALLBACK_URL" in m for m in missing))

    @override_settings(DEBUG=False, MPESA_ENVIRONMENT="production", MPESA_MODE="simulate")
    def test_simulate_mode_refused_in_production(self):
        with self.assertRaises(mpesa.MpesaConfigError):
            mpesa.mpesa_mode()

    # ------------------------------------------------------------------
    # Section C & E: Guest browse, Cart quote, Server-side Delivery Fee
    # ------------------------------------------------------------------
    def test_guest_can_browse_products_without_login(self):
        res = self.client.get("/api/products/")
        self.assertEqual(res.status_code, 200)
        results = res.data.get("results", res.data)
        self.assertEqual(len(results), 2)

    @override_settings(DELIVERY_FEE_KSH=250)
    def test_cart_quote_and_checkout_prevents_amount_tampering(self):
        buyer_api = self._auth(self.buyer)

        # Quote endpoint calculates 5*100 + 3*80 + 250 = 990
        quote = buyer_api.post(
            "/api/orders/quote/",
            {
                "items": [
                    {"product": self.tomatoes.id, "quantity_kg": 5},
                    {"product": self.maize.id, "quantity_kg": 3},
                ]
            },
            format="json",
        )
        self.assertEqual(quote.status_code, 200)
        self.assertEqual(quote.data["product_subtotal"], "740.00")
        self.assertEqual(quote.data["delivery_fee"], "250.00")
        self.assertEqual(quote.data["grand_total"], "990.00")

        # Tampered expected_total must be rejected and rolled back
        bad_checkout = buyer_api.post(
            "/api/orders/checkout/",
            {
                "items": [{"product": self.tomatoes.id, "quantity_kg": 5}],
                "delivery_address": "Westlands",
                "expected_total": "100.00",
            },
            format="json",
        )
        self.assertEqual(bad_checkout.status_code, 400)
        self.assertEqual(Order.objects.count(), 0)

    # ------------------------------------------------------------------
    # Test 5: Incorrect phone number
    # ------------------------------------------------------------------
    @override_settings(DEBUG=True, MPESA_ENVIRONMENT="sandbox", MPESA_MODE="simulate")
    def test_incorrect_phone_number_rejected(self):
        order = self._create_order()
        buyer_api = self._auth(self.buyer)
        for bad_phone in ("12345", "0812345678", "notaphone", ""):
            res = buyer_api.post(
                "/api/payments/initiate/",
                {"order": order.id, "phone": bad_phone},
                format="json",
            )
            self.assertEqual(res.status_code, 400)
        self.assertEqual(Payment.objects.count(), 0)

    # ------------------------------------------------------------------
    # Test 1, 9, 10: Successful STK Push -> Pending Admin Approval -> Admin Approval -> Seller Notification
    # ------------------------------------------------------------------
    @override_settings(
        DEBUG=True,
        MPESA_ENVIRONMENT="sandbox",
        MPESA_MODE="live",
        MPESA_SHORTCODE="174379",
        MPESA_TRANSACTION_TYPE="CustomerPayBillOnline",
        MPESA_CONSUMER_KEY="test_key",
        MPESA_CONSUMER_SECRET="test_secret",
        MPESA_PASSKEY="test_passkey",
        MPESA_CALLBACK_URL="https://demo.ngrok-free.app/api/payments/mpesa/callback/",
        DELIVERY_FEE_KSH=250,
    )
    def test_live_stk_push_callback_pending_approval_then_admin_approve_and_seller_flow(self):
        order = self._create_order(qty=5)  # 500 + 250 = 750
        buyer_api = self._auth(self.buyer)
        farmer_api = self._auth(self.farmer)
        admin_api = self._auth(self.admin)

        with patch("agricapp.services.mpesa.requests.get") as mock_get, patch(
            "agricapp.services.mpesa.requests.post"
        ) as mock_post:
            mock_get.return_value.status_code = 200
            mock_get.return_value.json.return_value = {"access_token": "tok_123"}

            mock_post.return_value.status_code = 200
            mock_post.return_value.content = b"{}"
            mock_post.return_value.json.return_value = {
                "ResponseCode": "0",
                "MerchantRequestID": "MR-1001",
                "CheckoutRequestID": "ws_CO_1001",
                "CustomerMessage": "Success. Request accepted for processing",
            }

            init_res = buyer_api.post(
                "/api/payments/initiate/",
                {"order": order.id, "phone": "0712345678"},
                format="json",
            )
            self.assertEqual(init_res.status_code, 201)
            payment = Payment.objects.get(pk=init_res.data["id"])
            self.assertEqual(payment.amount, Decimal("750.00"))
            self.assertEqual(payment.checkout_request_id, "ws_CO_1001")

            # Verify token was embedded in CallBackURL
            sent_payload = mock_post.call_args.kwargs["json"]
            self.assertIn(f"token={payment.callback_token}", sent_payload["CallBackURL"])

            # Fake callback with WRONG token must be ignored
            fake_cb = self.client.post(
                f"/api/payments/mpesa/callback/?token=wrong-token",
                {
                    "Body": {
                        "stkCallback": {
                            "MerchantRequestID": "MR-1001",
                            "CheckoutRequestID": "ws_CO_1001",
                            "ResultCode": 0,
                            "ResultDesc": "Success",
                            "CallbackMetadata": {
                                "Item": [
                                    {"Name": "Amount", "Value": 750},
                                    {"Name": "MpesaReceiptNumber", "Value": "FAKE123"},
                                ]
                            },
                        }
                    }
                },
                format="json",
            )
            self.assertEqual(fake_cb.status_code, 200)
            order.refresh_from_db()
            self.assertEqual(order.payment_status, Order.PaymentStatus.PENDING)

            # Now real Safaricom callback with valid token + mocked STK query verification
            mock_post.return_value.raise_for_status.return_value = None
            mock_post.return_value.json.return_value = {
                "ResultCode": "0",
                "CheckoutRequestID": "ws_CO_1001",
            }
            cb_res = self.client.post(
                f"/api/payments/mpesa/callback/?token={payment.callback_token}",
                {
                    "Body": {
                        "stkCallback": {
                            "MerchantRequestID": "MR-1001",
                            "CheckoutRequestID": "ws_CO_1001",
                            "ResultCode": 0,
                            "ResultDesc": "The service request is processed successfully.",
                            "CallbackMetadata": {
                                "Item": [
                                    {"Name": "Amount", "Value": 750},
                                    {"Name": "MpesaReceiptNumber", "Value": "UAB12XYZ99"},
                                    {"Name": "TransactionDate", "Value": 20261209161500},
                                    {"Name": "PhoneNumber", "Value": 254712345678},
                                ]
                            },
                        }
                    }
                },
                format="json",
            )
            self.assertEqual(cb_res.status_code, 200)

        order.refresh_from_db()
        payment.refresh_from_db()
        # Requirement D: Paid, NOT auto-approved for seller!
        self.assertEqual(payment.status, Payment.Status.SUCCESS)
        self.assertEqual(payment.mpesa_receipt, "UAB12XYZ99")
        self.assertIsNotNone(payment.transaction_date)
        self.assertEqual(order.payment_status, Order.PaymentStatus.PAID)
        self.assertEqual(order.approval_status, Order.ApprovalStatus.PENDING)
        self.assertEqual(order.status, Order.Status.PENDING_ADMIN_APPROVAL)

        # Admin got notified; seller did NOT get notified yet
        self.assertTrue(
            PaymentNotification.objects.filter(
                recipient=self.admin, order=order, notification_type="admin_approval_needed"
            ).exists()
        )
        self.assertFalse(
            PaymentNotification.objects.filter(recipient=self.farmer, order=order).exists()
        )

        # Seller cannot see or process unapproved order
        inc = farmer_api.get("/api/orders/incoming/")
        self.assertEqual(len(inc.data.get("results", inc.data)), 0)
        bad_ship = farmer_api.patch(
            f"/api/orders/{order.id}/status/",
            {"status": "in_transit"},
            format="json",
        )
        self.assertIn(bad_ship.status_code, (400, 404))

        # Seller analytics distinguishes paid sales vs approved orders
        analytics_before = farmer_api.get("/api/analytics/sales/")
        self.assertEqual(Decimal(str(analytics_before.data["paid_sales_total"])), Decimal("500"))
        self.assertEqual(Decimal(str(analytics_before.data["approved_sales_total"])), Decimal("0"))
        self.assertEqual(analytics_before.data["paid_orders_count"], 1)
        self.assertEqual(analytics_before.data["approved_orders_count"], 0)
        self.assertEqual(analytics_before.data["pending_approval_count"], 1)

        # Admin approves paid order -> Seller gets notified & can process
        approve_res = admin_api.post(
            f"/api/admin/orders/{order.id}/approve/",
            {"note": "M-Pesa receipt verified"},
            format="json",
        )
        self.assertEqual(approve_res.status_code, 200)
        order.refresh_from_db()
        self.assertEqual(order.approval_status, Order.ApprovalStatus.APPROVED)
        self.assertEqual(order.status, Order.Status.APPROVED)
        self.assertEqual(OrderApprovalAudit.objects.filter(order=order, decision="approved").count(), 1)
        self.assertTrue(
            PaymentNotification.objects.filter(
                recipient=self.farmer, order=order, notification_type="order_approved"
            ).exists()
        )

        # Now seller sees order & can ship and deliver
        inc_after = farmer_api.get("/api/orders/incoming/")
        self.assertEqual(len(inc_after.data.get("results", inc_after.data)), 1)
        ship_res = farmer_api.patch(
            f"/api/orders/{order.id}/status/",
            {"status": "in_transit"},
            format="json",
        )
        self.assertEqual(ship_res.status_code, 200)
        deliv_res = farmer_api.patch(
            f"/api/orders/{order.id}/status/",
            {"status": "delivered"},
            format="json",
        )
        self.assertEqual(deliv_res.status_code, 200)

        # Seller analytics now shows approved_sales_total = 500
        analytics_after = farmer_api.get("/api/analytics/sales/")
        self.assertEqual(Decimal(str(analytics_after.data["approved_sales_total"])), Decimal("500"))
        self.assertEqual(analytics_after.data["approved_orders_count"], 1)

    # ------------------------------------------------------------------
    # Tests 2, 3, 4: Failed, Cancelled, and Timeout (no PIN entered)
    # ------------------------------------------------------------------
    @override_settings(DEBUG=True, MPESA_ENVIRONMENT="sandbox", MPESA_MODE="simulate")
    def test_failed_cancelled_and_timeout_payments_not_counted_as_revenue(self):
        buyer_api = self._auth(self.buyer)
        farmer_api = self._auth(self.farmer)

        # Cancelled (1032)
        order1 = self._create_order(qty=2)
        r1 = buyer_api.post("/api/payments/initiate/", {"order": order1.id, "phone": "0712345678"}, format="json")
        self.assertEqual(r1.status_code, 201)
        sim1 = buyer_api.post(
            f"/api/payments/{r1.data['id']}/simulate/",
            {"success": False, "result_code": 1032},
            format="json",
        )
        self.assertEqual(sim1.status_code, 200)
        self.assertEqual(sim1.data["payment"]["status"], "cancelled")
        order1.refresh_from_db()
        self.assertEqual(order1.payment_status, Order.PaymentStatus.FAILED)

        # Failed (insufficient funds code 1)
        order2 = self._create_order(qty=3)
        r2 = buyer_api.post("/api/payments/initiate/", {"order": order2.id, "phone": "0712345678"}, format="json")
        sim2 = buyer_api.post(
            f"/api/payments/{r2.data['id']}/simulate/",
            {"success": False, "result_code": 1, "result_desc": "Insufficient balance"},
            format="json",
        )
        self.assertEqual(sim2.data["payment"]["status"], "failed")

        # User didn't enter PIN (timeout 1037)
        order3 = self._create_order(qty=4)
        r3 = buyer_api.post("/api/payments/initiate/", {"order": order3.id, "phone": "0712345678"}, format="json")
        sim3 = buyer_api.post(
            f"/api/payments/{r3.data['id']}/simulate/",
            {"success": False, "result_code": 1037, "result_desc": "DS timeout user cannot be reached"},
            format="json",
        )
        self.assertEqual(sim3.data["payment"]["status"], "failed")

        # Analytics must show 0 revenue and 0 paid orders
        analytics = farmer_api.get("/api/analytics/sales/")
        self.assertEqual(Decimal(str(analytics.data["paid_sales_total"])), Decimal("0"))
        self.assertEqual(analytics.data["paid_orders_count"], 0)

    # ------------------------------------------------------------------
    # Tests 6, 7, 8: Duplicate callback, Duplicate payment attempt, Amount mismatch
    # ------------------------------------------------------------------
    @override_settings(DEBUG=True, MPESA_ENVIRONMENT="sandbox", MPESA_MODE="simulate", DELIVERY_FEE_KSH=250)
    def test_duplicate_callback_duplicate_payment_and_amount_mismatch(self):
        buyer_api = self._auth(self.buyer)
        order = self._create_order(qty=5)  # grand_total = 750

        # Test 8a: Tampered amount in initiate request
        bad_amt = buyer_api.post(
            "/api/payments/initiate/",
            {"order": order.id, "phone": "0712345678", "amount": 1},
            format="json",
        )
        self.assertEqual(bad_amt.status_code, 400)

        # Initiate valid payment
        r = buyer_api.post("/api/payments/initiate/", {"order": order.id, "phone": "0712345678"}, format="json")
        self.assertEqual(r.status_code, 201)
        pid = r.data["id"]

        # Test 7a: Duplicate in-flight payment attempt blocked
        dup_attempt = buyer_api.post(
            "/api/payments/initiate/",
            {"order": order.id, "phone": "0712345678"},
            format="json",
        )
        self.assertEqual(dup_attempt.status_code, 400)

        # Test 8b: Callback with wrong amount (underpayment 100 vs 750) fails payment
        wrong_cb = buyer_api.post(
            f"/api/payments/{pid}/simulate/",
            {"success": True, "amount": 100},
            format="json",
        )
        self.assertEqual(wrong_cb.data["payment"]["status"], "failed")
        order.refresh_from_db()
        self.assertEqual(order.payment_status, Order.PaymentStatus.FAILED)

        # Retry succeeds
        r_retry = buyer_api.post("/api/payments/initiate/", {"order": order.id, "phone": "0712345678"}, format="json")
        self.assertEqual(r_retry.status_code, 201)
        pid2 = r_retry.data["id"]
        sim_ok = buyer_api.post(f"/api/payments/{pid2}/simulate/", {"success": True}, format="json")
        self.assertEqual(sim_ok.data["payment"]["status"], "success")

        # Test 6: Replaying identical callback is idempotent & does not duplicate notifications
        pay2 = Payment.objects.get(pk=pid2)
        notif_count_before = PaymentNotification.objects.count()
        _, msg = payments.apply_callback(pay2.raw_callback, token=str(pay2.callback_token))
        self.assertEqual(msg, "Already processed.")
        self.assertEqual(PaymentNotification.objects.count(), notif_count_before)
        self.assertEqual(Payment.objects.filter(order=order, status=Payment.Status.SUCCESS).count(), 1)

        # Test 7b: Cannot pay already-paid order
        repay = buyer_api.post("/api/payments/initiate/", {"order": order.id, "phone": "0712345678"}, format="json")
        self.assertEqual(repay.status_code, 400)

    # ------------------------------------------------------------------
    # Admin Rejection restores stock & records audit trail
    # ------------------------------------------------------------------
    @override_settings(DEBUG=True, MPESA_ENVIRONMENT="sandbox", MPESA_MODE="simulate", DELIVERY_FEE_KSH=250)
    def test_admin_reject_paid_order_restores_stock_and_audits(self):
        buyer_api = self._auth(self.buyer)
        admin_api = self._auth(self.admin)

        checkout = buyer_api.post(
            "/api/orders/checkout/",
            {
                "items": [{"product": self.tomatoes.id, "quantity_kg": 10}],
                "delivery_address": "Kilimani",
                "phone": "0712345678",
                "initiate_payment": True,
            },
            format="json",
        )
        self.assertEqual(checkout.status_code, 201)
        order_id = checkout.data["orders"][0]["id"]
        payment_id = checkout.data["payment"]["id"]

        self.tomatoes.refresh_from_db()
        self.assertEqual(self.tomatoes.quantity_kg, 40)

        buyer_api.post(f"/api/payments/{payment_id}/simulate/", {"success": True}, format="json")

        rej = admin_api.post(
            f"/api/admin/orders/{order_id}/reject/",
            {"reason": "Suspicious duplicate quantity"},
            format="json",
        )
        self.assertEqual(rej.status_code, 200)
        self.tomatoes.refresh_from_db()
        self.assertEqual(self.tomatoes.quantity_kg, 50)
        self.assertEqual(OrderApprovalAudit.objects.filter(order_id=order_id, decision="rejected").count(), 1)

        # Admin payment summary & audit trail endpoints
        summary = admin_api.get("/api/admin/payments/summary/")
        self.assertEqual(summary.status_code, 200)
        self.assertEqual(summary.data["counts"]["success"], 1)
        audit = admin_api.get("/api/admin/orders/audit-trail/")
        self.assertEqual(audit.status_code, 200)
        self.assertEqual(len(audit.data), 1)
        self.assertEqual(audit.data[0]["decision"], "rejected")

        # Buyer cannot pay someone else's order
        other_api = self._auth(self.other_buyer)
        order2 = self._create_order(qty=2, buyer=self.buyer)
        stolen = other_api.post("/api/payments/initiate/", {"order": order2.id, "phone": "0799999999"}, format="json")
        self.assertEqual(stolen.status_code, 400)
        # Non-admin cannot approve orders or view admin payments
        self.assertEqual(other_api.post(f"/api/admin/orders/{order2.id}/approve/").status_code, 403)
        self.assertEqual(other_api.get("/api/admin/payments/").status_code, 403)

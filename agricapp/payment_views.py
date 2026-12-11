"""Order checkout, M-Pesa STK Push payment, Daraja callback, and notification endpoints.

    POST   /api/orders/quote/            — server-calculated cart breakdown
    POST   /api/orders/checkout/         — create order(s) from cart (+ optional STK push)
    GET    /api/payments/config/         — M-Pesa mode & delivery fee
    GET    /api/payments/                — buyer's payment history (or all for admin)
    POST   /api/payments/initiate/       — buyer starts STK push for order(s)
    GET    /api/payments/{id}/           — poll one payment (buyer/admin)
    POST   /api/payments/{id}/simulate/  — dev-only: fire a realistic callback
    GET    /api/orders/{id}/payments/    — payment history for an order
    POST   /api/payments/mpesa/callback/ — Daraja callback (public; CSRF exempt)
    GET    /api/notifications/           — role-scoped payment/approval notifications
    GET    /api/admin/payments/          — admin transaction management
"""
from __future__ import annotations

import json
import logging
from decimal import Decimal

from django.conf import settings
from django.db import transaction
from django.db.models import Count, Q, Sum
from django.http import JsonResponse
from django.utils import timezone
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_POST
from rest_framework import mixins, permissions, serializers, status, viewsets
from rest_framework.decorators import action
from rest_framework.response import Response
from rest_framework.views import APIView

from .models import Order, Payment, PaymentNotification, Product, User
from .permissions import IsAdmin
from .serializers import OrderSerializer
from .services import mpesa, payments
from .services.payments import PaymentError

logger = logging.getLogger(__name__)


class PaymentSerializer(serializers.ModelSerializer):
    buyer_name = serializers.SerializerMethodField()
    product_name = serializers.SerializerMethodField()
    order_reference = serializers.SerializerMethodField()
    order_ids = serializers.SerializerMethodField()
    product_subtotal = serializers.SerializerMethodField()
    delivery_fee = serializers.SerializerMethodField()
    order_total = serializers.DecimalField(
        source="order.grand_total", max_digits=10, decimal_places=2, read_only=True
    )
    order_payment_status = serializers.CharField(source="order.payment_status", read_only=True)
    order_approval_status = serializers.CharField(source="order.approval_status", read_only=True)
    order_status = serializers.CharField(source="order.status", read_only=True)

    class Meta:
        model = Payment
        fields = [
            "id", "order", "order_reference", "order_ids", "product_subtotal", "delivery_fee",
            "order_total", "product_name", "buyer_name", "method", "amount", "phone_number",
            "status", "order_payment_status", "order_approval_status", "order_status",
            "mpesa_receipt", "result_code", "result_desc", "checkout_request_id",
            "merchant_request_id", "transaction_date", "created_at", "completed_at",
        ]
        read_only_fields = fields

    def _linked_orders(self, obj):
        linked = list(obj.orders.select_related("product", "buyer").all())
        if not linked and obj.order_id:
            linked = [obj.order]
        return linked

    def get_order_reference(self, obj):
        return obj.order_reference or f"ORD-{obj.order_id}"

    def get_order_ids(self, obj):
        return [o.id for o in self._linked_orders(obj)]

    def get_buyer_name(self, obj):
        if obj.buyer_id:
            return obj.buyer.username
        return obj.order.buyer.username if obj.order_id else ""

    def get_product_name(self, obj):
        linked = self._linked_orders(obj)
        if not linked:
            return ""
        names = [f"{o.product.name} ({o.quantity_kg}kg)" for o in linked]
        return ", ".join(names)

    def get_product_subtotal(self, obj):
        linked = self._linked_orders(obj)
        return str(sum((Decimal(o.total_price) for o in linked), Decimal("0")))

    def get_delivery_fee(self, obj):
        linked = self._linked_orders(obj)
        return str(sum((Decimal(o.delivery_fee) for o in linked), Decimal("0")))


class AdminPaymentSerializer(PaymentSerializer):
    class Meta(PaymentSerializer.Meta):
        fields = PaymentSerializer.Meta.fields + ["raw_callback", "verification_response"]
        read_only_fields = fields


class PaymentNotificationSerializer(serializers.ModelSerializer):
    order_reference = serializers.SerializerMethodField()
    order_status = serializers.CharField(source="order.status", read_only=True)
    payment_status = serializers.CharField(source="order.payment_status", read_only=True)
    approval_status = serializers.CharField(source="order.approval_status", read_only=True)

    class Meta:
        model = PaymentNotification
        fields = [
            "id", "order", "order_reference", "notification_type", "link_view", "message",
            "order_status", "payment_status", "approval_status", "is_read", "created_at",
        ]
        read_only_fields = fields

    def get_order_reference(self, obj):
        return f"ORD-{obj.order_id}" if obj.order_id else ""


def _build_cart_quote(items_raw):
    """Validate cart items and calculate server-side subtotal, delivery fee, and grand total."""
    if not isinstance(items_raw, list) or not items_raw:
        raise PaymentError("Add at least one product to your cart before checkout.")

    merged_qty: dict[int, int] = {}
    for entry in items_raw:
        if not isinstance(entry, dict):
            raise PaymentError("Invalid cart item payload.")
        try:
            pid = int(entry.get("product"))
            qty = int(entry.get("quantity_kg", 0))
        except (TypeError, ValueError):
            raise PaymentError("Invalid product or quantity in cart.")
        if qty < 1:
            raise PaymentError("Quantity must be at least 1kg for each product.")
        merged_qty[pid] = merged_qty.get(pid, 0) + qty

    products = {
        p.id: p
        for p in Product.objects.filter(id__in=merged_qty.keys()).select_related("farmer")
    }
    line_items = []
    product_subtotal = Decimal("0.00")

    for pid, qty in merged_qty.items():
        product = products.get(pid)
        if product is None or not product.is_approved or product.status == Product.Status.REMOVED:
            raise PaymentError("One of the selected products is no longer available.")
        if qty > product.quantity_kg:
            raise PaymentError(
                f"Only {product.quantity_kg}kg of {product.name} is available (requested {qty}kg)."
            )
        line_total = (Decimal(product.price_per_kg) * qty).quantize(Decimal("0.01"))
        product_subtotal += line_total
        line_items.append({
            "product": product.id,
            "product_obj": product,
            "name": product.name,
            "farmer_name": product.farmer.username,
            "unit_price": str(product.price_per_kg),
            "quantity_kg": qty,
            "line_total": str(line_total),
        })

    delivery_fee = Decimal(settings.DELIVERY_FEE_KSH).quantize(Decimal("0.01"))
    grand_total = (product_subtotal + delivery_fee).quantize(Decimal("0.01"))
    return line_items, product_subtotal, delivery_fee, grand_total


class CheckoutQuoteView(APIView):
    """POST /api/orders/quote/ — compute authoritative product subtotal + delivery charges."""

    permission_classes = [permissions.AllowAny]

    def post(self, request):
        try:
            items, subtotal, delivery_fee, grand_total = _build_cart_quote(request.data.get("items"))
        except PaymentError as exc:
            return Response({"detail": str(exc)}, status=status.HTTP_400_BAD_REQUEST)

        clean_items = [{k: v for k, v in item.items() if k != "product_obj"} for item in items]
        return Response({
            "items": clean_items,
            "product_subtotal": str(subtotal),
            "delivery_fee": str(delivery_fee),
            "grand_total": str(grand_total),
        })


class CheckoutOrdersView(APIView):
    """POST /api/orders/checkout/ — create order(s) with server-validated totals and optional STK push."""

    permission_classes = [permissions.IsAuthenticated]

    def post(self, request):
        if request.user.role != User.Role.BUYER:
            return Response(
                {"detail": "Only buyer accounts can place checkout orders."},
                status=status.HTTP_403_FORBIDDEN,
            )

        delivery_address = (request.data.get("delivery_address") or "").strip()
        if not delivery_address:
            profile = getattr(request.user, "buyer_profile", None)
            delivery_address = (
                (getattr(profile, "delivery_location", "") or request.user.location or "").strip()
            )

        initiate_payment = bool(request.data.get("initiate_payment", False))
        if "phone" in request.data:
            phone = (request.data.get("phone") or "").strip()
        else:
            phone = (request.user.phone or "").strip()
        expected_total = request.data.get("expected_total")
        if expected_total is None and "total_amount" in request.data:
            expected_total = request.data.get("total_amount")

        # Validate client-supplied price overrides if someone tried to tamper
        for forbidden_key in ("total_price", "delivery_fee", "grand_total"):
            if forbidden_key in request.data:
                client_val = payments._to_decimal(request.data.get(forbidden_key), default=None)
                if client_val is None:
                    return Response(
                        {"detail": f"Invalid {forbidden_key} value."},
                        status=status.HTTP_400_BAD_REQUEST,
                    )

        try:
            with transaction.atomic():
                items_raw = request.data.get("items")
                if not isinstance(items_raw, list) or not items_raw:
                    raise PaymentError("Add at least one product to your cart before checkout.")

                merged_qty: dict[int, int] = {}
                for entry in items_raw:
                    if not isinstance(entry, dict):
                        raise PaymentError("Invalid cart item payload.")
                    try:
                        pid = int(entry.get("product"))
                        qty = int(entry.get("quantity_kg", 0))
                    except (TypeError, ValueError):
                        raise PaymentError("Invalid product or quantity in cart.")
                    if qty < 1:
                        raise PaymentError("Quantity must be at least 1kg for each product.")
                    merged_qty[pid] = merged_qty.get(pid, 0) + qty

                locked_products = {
                    p.id: p
                    for p in Product.objects.select_for_update()
                    .filter(id__in=merged_qty.keys())
                    .select_related("farmer")
                }

                subtotal = Decimal("0.00")
                created_orders = []
                delivery_fee = Decimal(settings.DELIVERY_FEE_KSH).quantize(Decimal("0.01"))

                for idx, (pid, qty) in enumerate(merged_qty.items()):
                    product = locked_products.get(pid)
                    if product is None or not product.is_approved or product.status == Product.Status.REMOVED:
                        raise PaymentError("One of the selected products is no longer available.")
                    if qty > product.quantity_kg:
                        raise PaymentError(
                            f"Only {product.quantity_kg}kg of {product.name} is available (requested {qty}kg)."
                        )
                    line_total = (Decimal(product.price_per_kg) * qty).quantize(Decimal("0.01"))
                    subtotal += line_total
                    fee_for_row = delivery_fee if idx == 0 else Decimal("0.00")
                    order = Order.objects.create(
                        buyer=request.user,
                        product=product,
                        quantity_kg=qty,
                        total_price=line_total,
                        delivery_fee=fee_for_row,
                        delivery_address=delivery_address,
                    )
                    product.quantity_kg -= qty
                    if product.quantity_kg == 0:
                        product.status = Product.Status.SOLD_OUT
                    elif product.quantity_kg < 10:
                        product.status = Product.Status.LOW_STOCK
                    product.save(update_fields=["quantity_kg", "status", "updated_at"])
                    created_orders.append(order)

                grand_total = (subtotal + delivery_fee).quantize(Decimal("0.01"))
                if expected_total is not None and str(expected_total).strip() != "":
                    client_total = payments._to_decimal(expected_total, default=None)
                    if client_total is None or client_total.quantize(Decimal("1")) != grand_total.quantize(Decimal("1")):
                        raise PaymentError(
                            f"Total amount mismatch. Server-calculated total is KSh {grand_total}."
                        )
        except PaymentError as exc:
            return Response({"detail": str(exc)}, status=status.HTTP_400_BAD_REQUEST)

        payment_data = None
        if initiate_payment:
            try:
                payment = payments.initiate_mpesa_payment(
                    created_orders[0],
                    phone,
                    request.user,
                    extra_orders=created_orders[1:],
                    expected_amount=grand_total,
                )
                payment_data = PaymentSerializer(payment).data
                payment_data["mode"] = mpesa.mpesa_mode()
            except mpesa.MpesaConfigError as exc:
                return Response(
                    {
                        "detail": str(exc),
                        "code": "mpesa_not_configured",
                        "orders": OrderSerializer(created_orders, many=True, context={"request": request}).data,
                    },
                    status=status.HTTP_503_SERVICE_UNAVAILABLE,
                )
            except mpesa.MpesaValidationError as exc:
                return Response(
                    {
                        "detail": str(exc),
                        "orders": OrderSerializer(created_orders, many=True, context={"request": request}).data,
                    },
                    status=status.HTTP_400_BAD_REQUEST,
                )
            except mpesa.MpesaRequestError as exc:
                return Response(
                    {
                        "detail": str(exc),
                        "orders": OrderSerializer(created_orders, many=True, context={"request": request}).data,
                    },
                    status=status.HTTP_502_BAD_GATEWAY,
                )
            except PaymentError as exc:
                return Response(
                    {
                        "detail": str(exc),
                        "orders": OrderSerializer(created_orders, many=True, context={"request": request}).data,
                    },
                    status=status.HTTP_400_BAD_REQUEST,
                )

        return Response(
            {
                "orders": OrderSerializer(created_orders, many=True, context={"request": request}).data,
                "product_subtotal": str(subtotal),
                "delivery_fee": str(delivery_fee),
                "grand_total": str(grand_total),
                "payment": payment_data,
            },
            status=status.HTTP_201_CREATED,
        )


class PaymentConfigView(APIView):
    """Tells the frontend whether to show the real 'Pay with M-Pesa' button."""

    permission_classes = [permissions.IsAuthenticated]

    def get(self, request):
        try:
            mode = mpesa.mpesa_mode()
            error = None
        except mpesa.MpesaConfigError as exc:
            mode, error = "error", str(exc)

        return Response({
            "mode": mode,
            "configured": mpesa.is_configured(),
            "missing": mpesa.required_settings(),
            "environment": settings.MPESA_ENVIRONMENT,
            "transaction_type": settings.MPESA_TRANSACTION_TYPE,
            "delivery_fee": settings.DELIVERY_FEE_KSH,
            "min_order_amount": settings.MIN_ORDER_AMOUNT_KSH,
            "error": error,
        })


class InitiatePaymentView(APIView):
    """Body: {"order": <id>, "phone": "0712345678"} or {"orders": [<id1>, <id2>], "phone": "0712345678"}"""

    permission_classes = [permissions.IsAuthenticated]

    def post(self, request):
        order_id = request.data.get("order")
        order_ids_raw = request.data.get("orders")
        if "phone" in request.data:
            phone = (request.data.get("phone") or "").strip()
        else:
            phone = (request.user.phone or "").strip()
        expected_amount = request.data.get("amount")

        if order_ids_raw and isinstance(order_ids_raw, list):
            try:
                ids = [int(x) for x in order_ids_raw]
            except (TypeError, ValueError):
                return Response({"detail": "Invalid order ids."}, status=status.HTTP_400_BAD_REQUEST)
        elif order_id:
            try:
                ids = [int(order_id)]
            except (TypeError, ValueError):
                return Response({"detail": "Invalid order id."}, status=status.HTTP_400_BAD_REQUEST)
        else:
            return Response({"detail": "An order id is required."}, status=status.HTTP_400_BAD_REQUEST)

        orders = list(
            Order.objects.filter(pk__in=ids)
            .select_related("product", "buyer")
            .order_by("pk")
        )
        if len(orders) != len(set(ids)) or not orders:
            return Response({"detail": "Order not found."}, status=status.HTTP_404_NOT_FOUND)

        try:
            payment = payments.initiate_mpesa_payment(
                orders[0],
                phone,
                request.user,
                extra_orders=orders[1:],
                expected_amount=expected_amount,
            )
        except mpesa.MpesaConfigError as exc:
            return Response(
                {"detail": str(exc), "code": "mpesa_not_configured"},
                status=status.HTTP_503_SERVICE_UNAVAILABLE,
            )
        except mpesa.MpesaValidationError as exc:
            return Response({"detail": str(exc)}, status=status.HTTP_400_BAD_REQUEST)
        except mpesa.MpesaRequestError as exc:
            return Response({"detail": str(exc)}, status=status.HTTP_502_BAD_GATEWAY)
        except PaymentError as exc:
            return Response({"detail": str(exc)}, status=status.HTTP_400_BAD_REQUEST)

        payload = PaymentSerializer(payment).data
        payload["mode"] = mpesa.mpesa_mode()
        return Response(payload, status=status.HTTP_201_CREATED)


class PaymentViewSet(mixins.ListModelMixin, mixins.RetrieveModelMixin, viewsets.GenericViewSet):
    serializer_class = PaymentSerializer
    permission_classes = [permissions.IsAuthenticated]

    def get_queryset(self):
        user = self.request.user
        qs = (
            Payment.objects.select_related("order", "order__product", "order__buyer", "buyer")
            .prefetch_related("orders", "orders__product")
            .order_by("-created_at")
        )
        if user.role == User.Role.ADMIN or user.is_staff:
            return qs
        return qs.filter(Q(buyer=user) | Q(order__buyer=user)).distinct()

    @action(detail=True, methods=["post"])
    def simulate(self, request, pk=None):
        """Dev-only shortcut: run the callback pipeline for this payment."""
        payment = self.get_object()
        success = str(request.data.get("success", "true")).lower() not in {"false", "0", "no"}
        result_code = request.data.get("result_code")
        result_desc = request.data.get("result_desc")
        amount = request.data.get("amount")
        try:
            payment, message = payments.simulate_callback(
                payment,
                success=success,
                result_code=result_code,
                result_desc=result_desc,
                amount=amount,
            )
        except PaymentError as exc:
            return Response({"detail": str(exc)}, status=status.HTTP_400_BAD_REQUEST)
        return Response({"detail": message, "payment": self.get_serializer(payment).data})


class OrderPaymentsView(APIView):
    """GET /api/orders/{pk}/payments/ — the buyer, farmer (if approved), or admin may see it."""

    permission_classes = [permissions.IsAuthenticated]

    def get(self, request, pk):
        order = Order.objects.filter(pk=pk).select_related("product").first()
        if order is None:
            return Response({"detail": "Order not found."}, status=status.HTTP_404_NOT_FOUND)
        allowed = (
            order.buyer_id == request.user.id
            or (order.product.farmer_id == request.user.id and order.approval_status == Order.ApprovalStatus.APPROVED)
            or request.user.role == User.Role.ADMIN
            or request.user.is_staff
        )
        if not allowed:
            return Response({"detail": "Not allowed."}, status=status.HTTP_403_FORBIDDEN)
        qs = Payment.objects.filter(Q(order=order) | Q(orders=order)).distinct().order_by("-created_at")
        return Response(PaymentSerializer(qs, many=True).data)


@csrf_exempt
@require_POST
def mpesa_callback(request):
    """Safaricom posts the STK result here. Public, idempotent, never 500s.

    Daraja retries any non-200 response, so business errors are answered with
    200 and recorded in the Payment instead.
    """
    try:
        raw = request.body.decode("utf-8") or "{}"
        payload = json.loads(raw)
    except Exception:  # noqa: BLE001
        logger.exception("Malformed M-Pesa callback body")
        return JsonResponse({"ResultCode": 0, "ResultDesc": "Accepted"}, status=200)

    token = request.GET.get("token")
    try:
        payment, message = payments.apply_callback(payload, token=token)
    except Exception:  # noqa: BLE001 - never make Daraja retry a poison payload
        logger.exception("Error while applying M-Pesa callback")
        payment, message = None, "Internal error recorded."

    logger.info("M-Pesa callback: %s (payment=%s)", message, getattr(payment, "pk", None))
    return JsonResponse({"ResultCode": 0, "ResultDesc": "Accepted"})


class PaymentNotificationViewSet(mixins.ListModelMixin, viewsets.GenericViewSet):
    """GET /api/notifications/ — unread and recent payment/order notifications."""

    serializer_class = PaymentNotificationSerializer
    permission_classes = [permissions.IsAuthenticated]

    def get_queryset(self):
        return PaymentNotification.objects.filter(recipient=self.request.user).select_related("order")

    @action(detail=True, methods=["post"])
    def read(self, request, pk=None):
        notif = self.get_object()
        if not notif.is_read:
            notif.is_read = True
            notif.save(update_fields=["is_read"])
        return Response(self.get_serializer(notif).data)

    @action(detail=False, methods=["post"], url_path="read-all")
    def read_all(self, request):
        self.get_queryset().filter(is_read=False).update(is_read=True)
        return Response({"detail": "All notifications marked as read."})


class AdminPaymentViewSet(viewsets.ReadOnlyModelViewSet):
    """GET /api/admin/payments/ — everything the admin finance view needs."""

    queryset = (
        Payment.objects.select_related("order", "order__product", "order__buyer", "buyer")
        .prefetch_related("orders", "orders__product")
        .order_by("-created_at")
    )
    serializer_class = AdminPaymentSerializer
    permission_classes = [IsAdmin]
    search_fields = [
        "mpesa_receipt", "phone_number", "order_reference",
        "order__buyer__username", "order__product__name", "checkout_request_id",
    ]

    def get_queryset(self):
        qs = super().get_queryset()
        status_param = (self.request.query_params.get("status") or "").strip().lower()
        if status_param == "pending":
            qs = qs.filter(status__in=[Payment.Status.PENDING, Payment.Status.PROCESSING])
        elif status_param in {
            Payment.Status.SUCCESS,
            Payment.Status.FAILED,
            Payment.Status.CANCELLED,
            Payment.Status.PROCESSING,
        }:
            qs = qs.filter(status=status_param)
        return qs

    @action(detail=False, methods=["get"])
    def summary(self, request):
        agg = Payment.objects.values("status").annotate(count=Count("id"), total=Sum("amount"))
        by_status = {row["status"]: {"count": row["count"], "total": float(row["total"] or 0)} for row in agg}
        today = timezone.now().date()
        pending_count = (
            by_status.get("pending", {}).get("count", 0)
            + by_status.get("processing", {}).get("count", 0)
        )
        pending_total = (
            by_status.get("pending", {}).get("total", 0)
            + by_status.get("processing", {}).get("total", 0)
        )
        return Response({
            "by_status": list(agg),
            "counts": {
                "all": Payment.objects.count(),
                "success": by_status.get("success", {}).get("count", 0),
                "pending": pending_count,
                "failed": by_status.get("failed", {}).get("count", 0),
                "cancelled": by_status.get("cancelled", {}).get("count", 0),
                "pending_total": pending_total,
                "failed_total": by_status.get("failed", {}).get("total", 0),
                "cancelled_total": by_status.get("cancelled", {}).get("total", 0),
            },
            "collected_today": Payment.objects.filter(
                status=Payment.Status.SUCCESS, completed_at__date=today
            ).aggregate(total=Sum("amount"))["total"] or 0,
            "collected_total": Payment.objects.filter(status=Payment.Status.SUCCESS)
            .aggregate(total=Sum("amount"))["total"] or 0,
            "pending_admin_approval": Order.objects.filter(
                payment_status=Order.PaymentStatus.PAID,
                approval_status=Order.ApprovalStatus.PENDING,
            ).count(),
        })

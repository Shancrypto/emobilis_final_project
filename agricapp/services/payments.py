"""Payment workflow: initiate an STK push, settle callbacks, and manage admin order approval.

Rules enforced here:

* Only the buyer who placed the order can pay it.
* A cancelled, rejected, or already-paid order cannot be paid again.
* Concurrent duplicate payment attempts within the active STK window are blocked.
* The amount sent to Daraja is always the server-calculated ``grand_total``.
* Client-supplied amount overrides are rejected.
* Callbacks are matched by ``checkout_request_id``, verified by ``callback_token``
  and/or Daraja STK Query, deduplicated, and amount-checked.
* On successful payment: ``payment_status = PAID``, ``approval_status = PENDING``,
  ``order.status = PENDING_ADMIN_APPROVAL``, and administrators are notified.
* The seller is notified and allowed to process ONLY after administrator approval.
"""
from __future__ import annotations

import logging
from datetime import timedelta
from decimal import Decimal, InvalidOperation

from django.conf import settings
from django.db import transaction
from django.db.models import Q
from django.utils import timezone

from ..models import Order, OrderApprovalAudit, Payment, PaymentNotification, Product, User
from . import mpesa

logger = logging.getLogger(__name__)

ACTIVE_STK_WINDOW_SECONDS = 90


class PaymentError(Exception):
    """Business-rule violation while starting or settling a payment."""


class DuplicatePaymentError(PaymentError):
    """An active or completed payment already exists for this order."""


# ---------------------------------------------------------------------------
# Starting a payment
# ---------------------------------------------------------------------------
def initiate_mpesa_payment(
    order: Order,
    phone_number: str,
    user,
    extra_orders: list[Order] | None = None,
    expected_amount: Decimal | str | int | float | None = None,
) -> Payment:
    all_order_ids = [order.pk] + [o.pk for o in (extra_orders or []) if o.pk != order.pk]
    phone = mpesa.normalize_phone(phone_number)
    mode = mpesa.mpesa_mode()

    with transaction.atomic():
        locked_orders = list(
            Order.objects.select_for_update()
            .filter(pk__in=all_order_ids)
            .order_by("pk")
        )
        if len(locked_orders) != len(all_order_ids):
            raise PaymentError("One or more selected orders could not be found.")

        for ord_obj in locked_orders:
            if ord_obj.buyer_id != getattr(user, "id", None):
                raise PaymentError("You can only pay for your own orders.")
            if ord_obj.status == Order.Status.CANCELLED:
                raise PaymentError(f"Order #{ord_obj.pk} has been cancelled.")
            if ord_obj.payment_status == Order.PaymentStatus.PAID:
                raise DuplicatePaymentError(f"Order #{ord_obj.pk} is already paid.")
            if ord_obj.approval_status == Order.ApprovalStatus.REJECTED:
                raise PaymentError(f"Order #{ord_obj.pk} was rejected.")

        # Expire stale pending/processing attempts older than ACTIVE_STK_WINDOW_SECONDS
        cutoff = timezone.now() - timedelta(seconds=ACTIVE_STK_WINDOW_SECONDS)
        stale_qs = Payment.objects.select_for_update().filter(
            Q(order__in=locked_orders) | Q(orders__in=locked_orders),
            status__in=[Payment.Status.PENDING, Payment.Status.PROCESSING],
            created_at__lt=cutoff,
        ).distinct()
        stale_qs.update(
            status=Payment.Status.FAILED,
            result_desc="Timed out awaiting M-Pesa PIN confirmation.",
            completed_at=timezone.now(),
        )

        # Block rapid duplicate attempts while an STK push is still active
        active_exists = Payment.objects.filter(
            Q(order__in=locked_orders) | Q(orders__in=locked_orders),
            status__in=[Payment.Status.PENDING, Payment.Status.PROCESSING],
            created_at__gte=cutoff,
        ).exists()
        if active_exists:
            raise DuplicatePaymentError(
                "A payment prompt is already active for this order. "
                "Please enter your M-Pesa PIN or wait 90 seconds before retrying."
            )

        amount = sum((Decimal(o.grand_total) for o in locked_orders), Decimal("0")).quantize(Decimal("1"))
        if expected_amount is not None and str(expected_amount).strip() != "":
            client_amount = _to_decimal(expected_amount, default=None)
            if client_amount is None or client_amount.quantize(Decimal("1")) != amount:
                raise PaymentError(
                    f"Incorrect payment amount. Server-calculated total is KSh {amount}."
                )

        if amount < int(settings.MIN_ORDER_AMOUNT_KSH):
            raise PaymentError(f"Orders below KSh {settings.MIN_ORDER_AMOUNT_KSH} cannot be paid online.")

        primary_order = locked_orders[0]
        ref = (
            f"ORD-{primary_order.pk}"
            if len(locked_orders) == 1
            else f"ORD-{primary_order.pk}+{len(locked_orders) - 1}"
        )

        payment = Payment.objects.create(
            order=primary_order,
            order_reference=ref,
            buyer=user,
            initiated_by=user,
            method=Payment.Method.MPESA,
            amount=amount,
            phone_number=phone,
            status=Payment.Status.PENDING,
            checkout_request_id="",
        )
        payment.orders.set(locked_orders)

        Order.objects.filter(pk__in=[o.pk for o in locked_orders]).update(
            payment_status=Order.PaymentStatus.PENDING,
            updated_at=timezone.now(),
        )

    if mode == "simulate":
        payment.checkout_request_id = f"SIM-CRID-{payment.pk}"
        payment.merchant_request_id = f"SIM-MRID-{payment.pk}"
        payment.status = Payment.Status.PROCESSING
        payment.result_desc = "Simulated STK push sent to the customer's phone."
        payment.save(update_fields=[
            "checkout_request_id", "merchant_request_id", "status", "result_desc", "updated_at",
        ])
    else:
        try:
            body = mpesa.stk_push(
                phone_number=phone,
                amount=amount,
                account_reference=ref[:12],
                description=f"SmartAgric {ref}"[:13],
                callback_token=payment.callback_token,
            )
        except (mpesa.MpesaConfigError, mpesa.MpesaRequestError) as exc:
            payment.status = Payment.Status.FAILED
            payment.result_desc = str(exc)[:500]
            payment.completed_at = timezone.now()
            payment.save(update_fields=["status", "result_desc", "completed_at", "updated_at"])
            Order.objects.filter(
                pk__in=[o.pk for o in locked_orders],
                payment_status=Order.PaymentStatus.PENDING,
            ).update(payment_status=Order.PaymentStatus.FAILED, updated_at=timezone.now())
            raise

        payment.checkout_request_id = body.get("CheckoutRequestID", "") or ""
        payment.merchant_request_id = body.get("MerchantRequestID", "") or ""
        payment.status = Payment.Status.PROCESSING
        payment.result_desc = body.get("CustomerMessage", "") or body.get("ResponseDescription", "")
        payment.save(update_fields=[
            "checkout_request_id", "merchant_request_id", "status", "result_desc", "updated_at",
        ])

    return payment


# ---------------------------------------------------------------------------
# Settling a callback
# ---------------------------------------------------------------------------
def _to_decimal(value, default=Decimal("0")):
    try:
        return Decimal(str(value))
    except (InvalidOperation, TypeError, ValueError):
        return default


def _linked_orders_for(payment: Payment) -> list[Order]:
    linked_ids = list(payment.orders.values_list("pk", flat=True))
    if not linked_ids and payment.order_id:
        linked_ids = [payment.order_id]
    return list(Order.objects.select_for_update().filter(pk__in=linked_ids).order_by("pk"))


def _notify_admins_of_payment(payment: Payment, orders: list[Order], receipt: str) -> None:
    admins = list(User.objects.filter(Q(role=User.Role.ADMIN) | Q(is_staff=True), is_active=True))
    if not admins:
        return
    primary_order = orders[0]
    refs = ", ".join(f"#ORD-{o.pk}" for o in orders)
    msg = (
        f"Payment received for {refs} (Receipt {receipt}, KSh {payment.amount}). "
        f"Order is awaiting administrator approval."
    )
    PaymentNotification.objects.bulk_create([
        PaymentNotification(
            recipient=admin_user,
            order=primary_order,
            notification_type="admin_approval_needed",
            message=msg,
        )
        for admin_user in admins
    ])


def apply_callback(payload: dict, token: str | None = None) -> tuple[Payment | None, str]:
    """Apply a Daraja STK callback. Returns (payment, outcome message).

    Idempotent: safe to call twice with the same payload.
    """
    if not isinstance(payload, dict) or not isinstance((payload.get("Body") or {}).get("stkCallback"), dict):
        return None, "Invalid callback payload structure."

    flat = mpesa.parse_callback(payload)
    checkout_id = flat["checkout_request_id"]
    if not checkout_id:
        return None, "Callback has no CheckoutRequestID."

    with transaction.atomic():
        payment = (
            Payment.objects.select_for_update()
            .filter(checkout_request_id=checkout_id)
            .order_by("-created_at")
            .first()
        )
        if payment is None:
            logger.warning("M-Pesa callback for unknown CheckoutRequestID %s", checkout_id)
            return None, "Unknown CheckoutRequestID."

        # Verify callback authenticity via per-transaction UUID token and/or Daraja STK Query
        is_simulated = checkout_id.startswith("SIM-")
        if token is not None and str(token) != str(payment.callback_token):
            logger.warning("Rejected M-Pesa callback with invalid token for payment %s", payment.pk)
            return payment, "Invalid callback token."

        if token is None and not is_simulated:
            if not mpesa.is_configured():
                logger.warning("Rejected unauthenticated callback for payment %s", payment.pk)
                return payment, "Unverified callback rejected."
            try:
                payment.verification_response = mpesa.query_stk(checkout_id)
            except mpesa.MpesaRequestError as exc:
                logger.warning("STK verification failed for payment %s: %s", payment.pk, exc)
                return payment, "Unable to verify callback with Safaricom."

        # Duplicate callback protection
        if payment.status == Payment.Status.SUCCESS:
            return payment, "Already processed."
        if payment.status in {Payment.Status.FAILED, Payment.Status.CANCELLED} and payment.raw_callback:
            return payment, "Already processed."

        orders = _linked_orders_for(payment)
        if any(o.payment_status == Order.PaymentStatus.PAID for o in orders):
            payment.status = Payment.Status.FAILED
            payment.result_code = flat["result_code"]
            payment.result_desc = "Order already paid — duplicate payment rejected."
            payment.raw_callback = payload
            payment.completed_at = timezone.now()
            payment.save()
            return payment, "Order already paid."

        payment.result_code = flat["result_code"]
        payment.result_desc = flat["result_desc"]
        payment.raw_callback = payload
        payment.completed_at = timezone.now()

        if flat["result_code"] != "0":
            payment.status = (
                Payment.Status.CANCELLED if flat["result_code"] == "1032" else Payment.Status.FAILED
            )
            payment.save()
            for ord_obj in orders:
                if ord_obj.payment_status == Order.PaymentStatus.PENDING:
                    ord_obj.payment_status = Order.PaymentStatus.FAILED
                    ord_obj.save(update_fields=["payment_status", "updated_at"])
            return payment, f"Payment not completed: {flat['result_desc']}"

        receipt = flat["receipt"]
        if not receipt:
            payment.status = Payment.Status.FAILED
            payment.result_desc = "Successful callback missing M-Pesa receipt number."
            payment.save()
            for ord_obj in orders:
                if ord_obj.payment_status == Order.PaymentStatus.PENDING:
                    ord_obj.payment_status = Order.PaymentStatus.FAILED
                    ord_obj.save(update_fields=["payment_status", "updated_at"])
            return payment, "Successful callback without a receipt number."

        if Payment.objects.filter(mpesa_receipt=receipt).exclude(pk=payment.pk).exists():
            payment.status = Payment.Status.FAILED
            payment.result_desc = "Duplicate receipt — already credited to another payment."
            payment.save()
            return payment, "Duplicate receipt ignored."

        paid_amount = _to_decimal(flat["amount"], default=None)
        if paid_amount is None or paid_amount.quantize(Decimal("1")) != Decimal(payment.amount).quantize(Decimal("1")):
            payment.status = Payment.Status.FAILED
            payment.result_desc = (
                f"Amount mismatch: expected {payment.amount}, received {flat['amount']}."
            )
            payment.save()
            for ord_obj in orders:
                if ord_obj.payment_status == Order.PaymentStatus.PENDING:
                    ord_obj.payment_status = Order.PaymentStatus.FAILED
                    ord_obj.save(update_fields=["payment_status", "updated_at"])
            return payment, payment.result_desc

        # Cross-check with Daraja STK Query in live mode if not already checked
        if not is_simulated and mpesa.is_configured() and payment.verification_response is None:
            try:
                payment.verification_response = mpesa.query_stk(checkout_id)
            except mpesa.MpesaVerificationError:
                payment.status = Payment.Status.FAILED
                payment.result_desc = "Safaricom STK Query did not confirm this payment."
                payment.save()
                for ord_obj in orders:
                    if ord_obj.payment_status == Order.PaymentStatus.PENDING:
                        ord_obj.payment_status = Order.PaymentStatus.FAILED
                        ord_obj.save(update_fields=["payment_status", "updated_at"])
                return payment, payment.result_desc
            except mpesa.MpesaRequestError as exc:
                # Token already matched the per-transaction UUID; log transient query outage.
                logger.warning("STK Query cross-check skipped due to network error: %s", exc)

        tx_date = mpesa.parse_transaction_date(flat["transaction_date"]) or timezone.now()
        payment.status = Payment.Status.SUCCESS
        payment.mpesa_receipt = receipt
        payment.transaction_date = tx_date
        if flat["phone"]:
            payment.phone_number = flat["phone"]
        payment.save()

        # IMPORTANT BUSINESS RULE:
        # Payment becomes PAID; order becomes PENDING ADMIN APPROVAL (NOT approved for seller).
        for ord_obj in orders:
            ord_obj.payment_status = Order.PaymentStatus.PAID
            ord_obj.paid_at = tx_date
            ord_obj.approval_status = Order.ApprovalStatus.PENDING
            ord_obj.status = Order.Status.PENDING_ADMIN_APPROVAL
            ord_obj.save(update_fields=[
                "payment_status", "paid_at", "approval_status", "status", "updated_at",
            ])

        _notify_admins_of_payment(payment, orders, receipt)
        if payment.buyer_id:
            PaymentNotification.objects.create(
                recipient_id=payment.buyer_id,
                order=orders[0],
                notification_type="payment_received",
                message=(
                    f"Payment successful! Your M-Pesa transaction ({receipt}, KSh {payment.amount}) "
                    f"for {payment.order_reference or f'ORD-{orders[0].pk}'} has been received. "
                    f"Your order is awaiting administrator approval."
                ),
            )

    return payment, "Payment successful."


def simulate_callback(
    payment: Payment,
    success: bool = True,
    result_code: int | str | None = None,
    result_desc: str | None = None,
    amount: Decimal | float | None = None,
) -> tuple[Payment | None, str]:
    """MPESA_MODE=simulate: build a realistic payload and run the real pipeline."""
    if mpesa.mpesa_mode() != "simulate":
        raise PaymentError("Simulated callbacks are only available in MPESA_MODE=simulate.")
    payload = mpesa.simulate_payload(
        payment,
        success=success,
        result_code=result_code,
        result_desc=result_desc,
        amount=amount,
    )
    return apply_callback(payload, token=str(payment.callback_token))


# ---------------------------------------------------------------------------
# Admin Order Approval / Rejection Workflow
# ---------------------------------------------------------------------------
def approve_paid_order(order: Order, admin_user, note: str = "") -> Order:
    """Approve a paid order so the seller is notified and can process it."""
    with transaction.atomic():
        locked = Order.objects.select_for_update().select_related("product", "product__farmer", "buyer").get(pk=order.pk)
        if locked.payment_status != Order.PaymentStatus.PAID:
            raise PaymentError("Only paid orders can be approved.")
        if locked.approval_status != Order.ApprovalStatus.PENDING:
            raise PaymentError(f"Order #{locked.pk} has already been {locked.approval_status}.")

        now = timezone.now()
        locked.approval_status = Order.ApprovalStatus.APPROVED
        locked.status = Order.Status.APPROVED
        locked.approved_at = now
        locked.approved_by = admin_user
        locked.save(update_fields=[
            "approval_status", "status", "approved_at", "approved_by", "updated_at",
        ])

        OrderApprovalAudit.objects.create(
            order=locked,
            administrator=admin_user,
            decision=Order.ApprovalStatus.APPROVED,
            note=note.strip(),
        )

        # Notify Seller NOW (never before admin approval)
        PaymentNotification.objects.create(
            recipient=locked.product.farmer,
            order=locked,
            notification_type="order_approved",
            message=(
                f"Order #ORD-{locked.pk} ({locked.product.name} x{locked.quantity_kg}kg, "
                f"KSh {locked.total_price}) has been paid and approved by administrator. "
                f"You can now process and dispatch this order."
            ),
        )
        # Notify Buyer
        PaymentNotification.objects.create(
            recipient=locked.buyer,
            order=locked,
            notification_type="order_approved",
            message=(
                f"Your paid order #ORD-{locked.pk} ({locked.product.name}) has been approved "
                f"by an administrator and sent to the seller for processing."
            ),
        )
    return locked


def reject_paid_order(order: Order, admin_user, reason: str = "") -> Order:
    """Reject a paid order, restore stock, audit the decision, and notify the buyer."""
    clean_reason = (reason or "").strip()
    if not clean_reason:
        raise PaymentError("Please provide a reason for rejecting this order.")

    with transaction.atomic():
        locked = Order.objects.select_for_update().select_related("product", "buyer").get(pk=order.pk)
        if locked.payment_status != Order.PaymentStatus.PAID:
            raise PaymentError("Only paid orders can be reviewed for approval/rejection.")
        if locked.approval_status != Order.ApprovalStatus.PENDING:
            raise PaymentError(f"Order #{locked.pk} has already been {locked.approval_status}.")

        now = timezone.now()
        locked.approval_status = Order.ApprovalStatus.REJECTED
        locked.status = Order.Status.REJECTED
        locked.approved_at = now
        locked.approved_by = admin_user
        locked.rejection_reason = clean_reason
        locked.save(update_fields=[
            "approval_status", "status", "approved_at", "approved_by", "rejection_reason", "updated_at",
        ])

        product = Product.objects.select_for_update().get(pk=locked.product_id)
        product.quantity_kg += locked.quantity_kg
        if product.quantity_kg >= 10:
            product.status = Product.Status.ACTIVE
        elif product.quantity_kg > 0:
            product.status = Product.Status.LOW_STOCK
        product.save(update_fields=["quantity_kg", "status", "updated_at"])

        OrderApprovalAudit.objects.create(
            order=locked,
            administrator=admin_user,
            decision=Order.ApprovalStatus.REJECTED,
            note=clean_reason,
        )

        PaymentNotification.objects.create(
            recipient=locked.buyer,
            order=locked,
            notification_type="order_rejected",
            message=(
                f"Your order #ORD-{locked.pk} ({locked.product.name}) was rejected by an administrator. "
                f"Reason: {clean_reason}"
            ),
        )
    return locked

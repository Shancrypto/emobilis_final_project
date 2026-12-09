"""Backfill payment/approval state for orders that predate the payment system.

An order that was already `status='paid'` was marked paid by the seller before
a payment record existed. So the analytics stay correct, those orders get
`payment_status='paid'`, `paid_at` and an approved status, plus a matching
`Payment` row with method='cash' and a synthetic receipt.

Idempotent: safe to run twice (only touches rows still defaulted to 'unpaid',
and the synthetic receipt is unique, so the order can never be credited twice).
Nothing is deleted and no other row is modified.
"""
from django.db import migrations


def _aware(value):
    """Convert a naive datetime to Africa/Nairobi-aware (project USE_TZ=True)."""
    from datetime import timezone as tz

    if value is None:
        return None
    if value.tzinfo is None:
        return value.replace(tzinfo=tz.utc)
    return value


def backfill_legacy_paid_orders(apps, schema_editor):
    Order = apps.get_model("agricapp", "Order")
    Payment = apps.get_model("agricapp", "Payment")

    legacy = Order.objects.filter(status="paid", payment_status="unpaid")
    for order in legacy:
        paid_at = _aware(order.updated_at or order.created_at)
        order.payment_status = "paid"
        order.paid_at = paid_at
        # The seller already accepted those orders, so treat them as approved.
        if order.approval_status == "pending":
            order.approval_status = "approved"
            order.approved_at = paid_at
        order.save(update_fields=["payment_status", "paid_at", "approval_status", "approved_at"])

        receipt = f"LEGACY-{order.pk}"
        if not Payment.objects.filter(mpesa_receipt=receipt).exists():
            Payment.objects.create(
                order=order,
                method="cash",
                amount=order.total_price,
                status="success",
                mpesa_receipt=receipt,
                result_code="0",
                result_desc="Imported from a legacy 'paid' order (pre payment system).",
                completed_at=paid_at,
            )


def reverse_noop(apps, schema_editor):
    """Additive data only — reversing would destroy evidence, so do nothing."""


class Migration(migrations.Migration):

    dependencies = [
        ("agricapp", "0005_payment_and_workflow"),
    ]

    operations = [
        migrations.RunPython(backfill_legacy_paid_orders, reverse_noop),
    ]

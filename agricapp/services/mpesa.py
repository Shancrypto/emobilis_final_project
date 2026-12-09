"""M-Pesa (Safaricom Daraja) integration for order payments.

Two modes, chosen by `MPESA_MODE`:

* ``live``     — real STK Push against Daraja. Requires your own app's
                 consumer key/secret/passkey and an HTTPS callback URL.
* ``simulate`` — dev-only. No network call is made: a *realistic* Daraja
                 callback payload is passed through the real callback pipeline so
                 dedupe, amount validation, order updates, and admin approval can
                 be exercised end to end. Refuses to run when
                 ``MPESA_ENVIRONMENT=production`` or ``DEBUG=False``.

Nothing here invents credentials: with empty/placeholder keys ``live`` mode
raises ``MpesaConfigError`` and the API returns a clear 503 to the caller.
"""
from __future__ import annotations

import base64
import ipaddress
import logging
import re
from datetime import datetime
from decimal import Decimal
from urllib.parse import urlencode, urlsplit
from zoneinfo import ZoneInfo

import requests
from django.conf import settings
from django.utils import timezone

logger = logging.getLogger(__name__)

SANDBOX_BASE = "https://sandbox.safaricom.co.ke"
PRODUCTION_BASE = "https://api.safaricom.co.ke"
NAIROBI_TZ = ZoneInfo("Africa/Nairobi")

_PLACEHOLDERS = {
    "your_consumer_key",
    "your_consumer_secret",
    "your_passkey",
    "your_https_callback_url",
}


class MpesaError(Exception):
    """Base error for anything M-Pesa related."""


class MpesaConfigError(MpesaError):
    """Missing/incorrect configuration (keys, shortcode, callback URL)."""


class MpesaValidationError(MpesaError):
    """Bad input from the user (e.g. an invalid phone number or amount)."""


class MpesaRequestError(MpesaError):
    """Daraja was unreachable or rejected the request."""


class MpesaVerificationError(MpesaRequestError):
    """Daraja explicitly reported that the transaction was not successful."""


# ---------------------------------------------------------------------------
# Configuration helpers
# ---------------------------------------------------------------------------
def mpesa_mode() -> str:
    mode = (settings.MPESA_MODE or "live").strip().lower()
    if mode not in {"live", "simulate"}:
        raise MpesaConfigError("MPESA_MODE must be live or simulate.")
    if mode == "simulate":
        env = (settings.MPESA_ENVIRONMENT or "").strip().lower()
        if env == "production" or not settings.DEBUG:
            raise MpesaConfigError(
                "MPESA_MODE=simulate is a development-only emulator and is refused "
                "when DEBUG is off or MPESA_ENVIRONMENT=production."
            )
    return mode


def _base_url() -> str:
    env = (settings.MPESA_ENVIRONMENT or "sandbox").strip().lower()
    if env == "production":
        return PRODUCTION_BASE
    return SANDBOX_BASE


def normalize_phone(raw: str) -> str:
    """Return 2547XXXXXXXX (or 2541XXXXXXXX) from 07.., 01.., +254.., 254...

    Raises MpesaValidationError for anything that is not a Kenyan mobile
    number, so a typo never reaches Daraja.
    """
    digits = re.sub(r"\D", "", str(raw or ""))
    if digits.startswith("254"):
        digits = digits[3:]
    elif digits.startswith("0"):
        digits = digits[1:]
    if not re.fullmatch(r"[17]\d{8}", digits):
        raise MpesaValidationError(
            "Enter a valid Safaricom number, e.g. 0712345678 or 254712345678."
        )
    return "254" + digits


def required_settings() -> list[str]:
    """Names/descriptions of settings that must be valid for live STK Push."""
    missing = []
    for name in ("MPESA_CONSUMER_KEY", "MPESA_CONSUMER_SECRET", "MPESA_PASSKEY", "MPESA_SHORTCODE"):
        val = str(getattr(settings, name, "") or "").strip()
        if not val or val in _PLACEHOLDERS:
            missing.append(name)

    callback = str(getattr(settings, "MPESA_CALLBACK_URL", "") or "").strip()
    if not callback or callback in _PLACEHOLDERS:
        missing.append("MPESA_CALLBACK_URL (must be a public HTTPS URL)")
    else:
        parsed = urlsplit(callback)
        host = parsed.hostname or ""
        local = host in {"localhost", ""} or host.endswith(".localhost")
        try:
            local = local or not ipaddress.ip_address(host).is_global
        except ValueError:
            pass
        if parsed.scheme != "https" or local or parsed.username or parsed.password or parsed.query or parsed.fragment:
            missing.append("MPESA_CALLBACK_URL (must be a public HTTPS URL without query/credentials)")

    env = (getattr(settings, "MPESA_ENVIRONMENT", "") or "").strip().lower()
    kind = (getattr(settings, "MPESA_TRANSACTION_TYPE", "") or "").strip()
    shortcode = str(getattr(settings, "MPESA_SHORTCODE", "") or "").strip()

    if env not in {"sandbox", "production"}:
        missing.append("MPESA_ENVIRONMENT (sandbox or production)")
    if kind not in {"CustomerPayBillOnline", "CustomerBuyGoodsOnline"}:
        missing.append("MPESA_TRANSACTION_TYPE (CustomerPayBillOnline or CustomerBuyGoodsOnline)")
    if shortcode == "174379" and env != "sandbox":
        missing.append("MPESA_SHORTCODE (174379 is a sandbox test shortcode, not valid for production)")
    if shortcode == "174379" and kind == "CustomerBuyGoodsOnline":
        missing.append(
            "MPESA_SHORTCODE/MPESA_TRANSACTION_TYPE (174379 is a sandbox PayBill shortcode; "
            "use CustomerPayBillOnline in sandbox or configure a Daraja-supported Till for Buy Goods)"
        )
    return missing


def is_configured() -> bool:
    return not required_settings()


# ---------------------------------------------------------------------------
# Live Daraja calls
# ---------------------------------------------------------------------------
def get_access_token(timeout: int = 15) -> str:
    missing = required_settings()
    if missing:
        raise MpesaConfigError("M-Pesa is not configured yet: " + ", ".join(missing))

    try:
        resp = requests.get(
            f"{_base_url()}/oauth/v1/generate",
            params={"grant_type": "client_credentials"},
            auth=(settings.MPESA_CONSUMER_KEY, settings.MPESA_CONSUMER_SECRET),
            timeout=timeout,
        )
    except requests.RequestException as exc:
        raise MpesaRequestError(f"Could not reach Safaricom: {exc}") from exc

    if resp.status_code != 200:
        raise MpesaRequestError(
            f"Daraja rejected the credentials (HTTP {resp.status_code}). "
            "Check MPESA_CONSUMER_KEY/SECRET."
        )
    token = resp.json().get("access_token")
    if not token:
        raise MpesaRequestError("Daraja did not return an access token.")
    return token


def stk_push(
    phone_number: str,
    amount: Decimal | int,
    account_reference: str,
    description: str,
    timeout: int = 20,
    callback_token=None,
) -> dict:
    """Send the STK prompt. Returns Daraja's JSON body on success."""
    missing = required_settings()
    if missing:
        raise MpesaConfigError("M-Pesa is not configured yet: " + ", ".join(missing))

    phone = normalize_phone(phone_number)
    decimal_amount = Decimal(amount)
    if not decimal_amount.is_finite() or decimal_amount != decimal_amount.to_integral_value():
        raise MpesaValidationError("M-Pesa requires an exact whole-shilling total; rounding is not allowed.")
    whole_amount = int(decimal_amount)
    if whole_amount < 1:
        raise MpesaValidationError("M-Pesa only accepts whole-shilling amounts of at least 1.")

    timestamp = datetime.now(NAIROBI_TZ).strftime("%Y%m%d%H%M%S")
    shortcode = str(settings.MPESA_SHORTCODE).strip()
    password_bytes = f"{shortcode}{settings.MPESA_PASSKEY}{timestamp}".encode("utf-8")
    password = base64.b64encode(password_bytes).decode("ascii")

    transaction_type = (settings.MPESA_TRANSACTION_TYPE or "CustomerPayBillOnline").strip()
    if transaction_type not in {"CustomerPayBillOnline", "CustomerBuyGoodsOnline"}:
        raise MpesaConfigError(
            "MPESA_TRANSACTION_TYPE must be CustomerPayBillOnline (Paybill) "
            "or CustomerBuyGoodsOnline (Till)."
        )

    till_number = str(getattr(settings, "MPESA_TILL_NUMBER", "") or "").strip()
    party_b = (till_number or shortcode) if transaction_type == "CustomerBuyGoodsOnline" else shortcode
    callback_url = settings.MPESA_CALLBACK_URL
    if callback_token:
        callback_url = f"{callback_url}?{urlencode({'token': str(callback_token)})}"

    payload = {
        "BusinessShortCode": shortcode,
        "Password": password,
        "Timestamp": timestamp,
        "TransactionType": transaction_type,
        "Amount": whole_amount,
        "PartyA": phone,
        "PartyB": party_b,
        "PhoneNumber": phone,
        "CallBackURL": callback_url,
        "AccountReference": (account_reference or settings.MPESA_ACCOUNT_REF)[:12],
        "TransactionDesc": (description or "Smart Agric order")[:13],
    }

    try:
        resp = requests.post(
            f"{_base_url()}/mpesa/stkpush/v1/processrequest",
            json=payload,
            headers={
                "Authorization": f"Bearer {get_access_token()}",
                "Content-Type": "application/json",
            },
            timeout=timeout,
        )
    except requests.RequestException as exc:
        raise MpesaRequestError(f"Could not reach Safaricom: {exc}") from exc

    body = resp.json() if resp.content else {}
    if resp.status_code >= 400 or str(body.get("ResponseCode", "")) not in {"0", ""}:
        message = (
            body.get("errorMessage")
            or body.get("ResponseDescription")
            or f"Daraja returned HTTP {resp.status_code}"
        )
        raise MpesaRequestError(message)

    if str(body.get("ResponseCode")) != "0":
        raise MpesaRequestError(body.get("ResponseDescription") or "STK push was rejected.")
    return body


# ---------------------------------------------------------------------------
# Callback parsing (shared by live and simulate)
# ---------------------------------------------------------------------------
def parse_transaction_date(raw: str):
    """Parse Daraja's YYYYMMDDHHMMSS timestamp into an Africa/Nairobi aware datetime."""
    cleaned = re.sub(r"\D", "", str(raw or ""))
    if len(cleaned) != 14:
        return None
    try:
        naive = datetime.strptime(cleaned, "%Y%m%d%H%M%S")
        return naive.replace(tzinfo=NAIROBI_TZ)
    except ValueError:
        return None


def parse_callback(payload: dict) -> dict:
    """Flatten a Daraja STK callback into a predictable dict.

    Returns keys: result_code, result_desc, merchant_request_id,
    checkout_request_id, receipt, amount, phone, transaction_date.
    """
    if not isinstance(payload, dict):
        return {
            "result_code": "",
            "result_desc": "",
            "merchant_request_id": "",
            "checkout_request_id": "",
            "receipt": "",
            "amount": None,
            "phone": "",
            "transaction_date": "",
        }
    body = payload.get("Body") or {}
    callback = body.get("stkCallback") or {}
    if not isinstance(callback, dict):
        callback = {}

    flat = {
        "result_code": str(callback.get("ResultCode", "")),
        "result_desc": callback.get("ResultDesc", "") or "",
        "merchant_request_id": callback.get("MerchantRequestID", "") or "",
        "checkout_request_id": callback.get("CheckoutRequestID", "") or "",
        "receipt": "",
        "amount": None,
        "phone": "",
        "transaction_date": "",
    }

    metadata = callback.get("CallbackMetadata") or {}
    for item in metadata.get("Item") or []:
        name = item.get("Name")
        value = item.get("Value")
        if name == "MpesaReceiptNumber":
            flat["receipt"] = str(value or "")
        elif name == "Amount":
            flat["amount"] = value
        elif name == "PhoneNumber":
            flat["phone"] = str(value or "")
        elif name == "TransactionDate":
            flat["transaction_date"] = str(value or "")

    return flat


def simulate_payload(
    payment,
    success: bool = True,
    result_code: int | str | None = None,
    result_desc: str | None = None,
    amount: float | Decimal | None = None,
    receipt: str | None = None,
) -> dict:
    """Build a realistic Daraja callback payload for MPESA_MODE=simulate."""
    if result_code is None:
        code = 0 if success else 1032
    else:
        code = int(result_code)

    if result_desc is None:
        if code == 0:
            desc = "The service request is processed successfully."
        elif code == 1032:
            desc = "Request cancelled by user"
        elif code == 1037:
            desc = "DS timeout user cannot be reached"
        else:
            desc = "The balance is insufficient for the transaction."
    else:
        desc = result_desc

    callback = {
        "MerchantRequestID": payment.merchant_request_id or f"SIM-MRID-{payment.pk}",
        "CheckoutRequestID": payment.checkout_request_id or f"SIM-CRID-{payment.pk}",
        "ResultCode": code,
        "ResultDesc": desc,
    }
    if code == 0:
        tx_receipt = receipt or f"SIM{payment.pk:04d}{int(timezone.now().timestamp()) % 100000:05d}"
        tx_amount = float(amount if amount is not None else payment.amount)
        callback["CallbackMetadata"] = {
            "Item": [
                {"Name": "Amount", "Value": tx_amount},
                {"Name": "MpesaReceiptNumber", "Value": tx_receipt},
                {"Name": "TransactionDate", "Value": int(datetime.now(NAIROBI_TZ).strftime("%Y%m%d%H%M%S"))},
                {"Name": "PhoneNumber", "Value": int(normalize_phone(payment.phone_number))},
            ]
        }
    return {"Body": {"stkCallback": callback}}


def query_stk(checkout_request_id: str, timeout: int = 20) -> dict:
    """Independently verify a successful callback using Daraja's STK query API."""
    timestamp = datetime.now(NAIROBI_TZ).strftime("%Y%m%d%H%M%S")
    shortcode = str(settings.MPESA_SHORTCODE).strip()
    password = base64.b64encode(f"{shortcode}{settings.MPESA_PASSKEY}{timestamp}".encode("utf-8")).decode("ascii")
    try:
        response = requests.post(
            f"{_base_url()}/mpesa/stkpushquery/v1/query",
            json={
                "BusinessShortCode": shortcode,
                "Password": password,
                "Timestamp": timestamp,
                "CheckoutRequestID": checkout_request_id,
            },
            headers={
                "Authorization": f"Bearer {get_access_token()}",
                "Content-Type": "application/json",
            },
            timeout=timeout,
        )
        response.raise_for_status()
        body = response.json()
    except (requests.RequestException, ValueError) as exc:
        raise MpesaRequestError("Unable to verify payment with Safaricom.") from exc

    if str(body.get("ResultCode", "")) != "0":
        raise MpesaVerificationError("Safaricom has not verified this successful payment.")
    if body.get("CheckoutRequestID") not in {None, "", checkout_request_id}:
        raise MpesaVerificationError("Safaricom returned a different checkout reference.")
    return body

"""Template context shared by every page.

`notifications` is referenced in agric/settings.py and needs to exist on import,
otherwise Django raises ImproperlyConfigured on the first template render.
"""


def notifications(request):
    """Unread messages / pending verification counts for the nav badge.

    Anonymous visitors get zeros; a broken DB must never break rendering.
    """
    user = getattr(request, "user", None)
    if user is None or not user.is_authenticated:
        return {
            "unread_messages": 0,
            "pending_verification": 0,
            "is_farmer": False,
            "is_buyer": False,
            "is_driver": False,
            "is_admin": False,
        }

    context = {
        "unread_messages": 0,
        "pending_verification": 0,
        "is_farmer": user.role == "farmer",
        "is_buyer": user.role == "buyer",
        "is_driver": user.role == "driver",
        "is_admin": user.role == "admin" or user.is_staff,
    }

    try:
        from .models import Message

        context["unread_messages"] = Message.objects.filter(
            recipient=user, is_read=False
        ).count()
        context["pending_verification"] = (
            0 if user.verification_status == "approved" else 1
        )
    except Exception:  # noqa: BLE001 - never break page rendering for a badge
        pass

    return context

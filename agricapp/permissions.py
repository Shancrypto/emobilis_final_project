from rest_framework import permissions


class IsFarmer(permissions.BasePermission):
    """Only users with role=farmer may create/edit products."""

    def has_permission(self, request, view):
        if request.method in permissions.SAFE_METHODS:
            return True
        return bool(request.user and request.user.is_authenticated and request.user.role == "farmer")


class IsOwnerOrReadOnly(permissions.BasePermission):
    """Object-level check: only the farmer who owns a product (or the
    sender of a message, etc.) can modify/delete it."""

    owner_field = "farmer"

    def has_object_permission(self, request, view, obj):
        if request.method in permissions.SAFE_METHODS:
            return True
        owner = getattr(obj, self.owner_field, None)
        return owner == request.user


class IsAdmin(permissions.BasePermission):
    """Only users with role=admin or is_staff can access."""

    def has_permission(self, request, view):
        return bool(request.user and request.user.is_authenticated and (request.user.role == "admin" or request.user.is_staff))

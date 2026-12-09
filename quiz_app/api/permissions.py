"""Permissions of the quiz app."""
from rest_framework.permissions import BasePermission


class IsQuizOwner(BasePermission):
    """Only the creator of a quiz may read, change or delete it."""

    message = 'You do not have permission to access this quiz.'

    def has_object_permission(self, request, view, obj):
        """Allow access only to the owner of the quiz."""
        return obj.user == request.user

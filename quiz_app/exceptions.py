"""Errors of the quiz pipeline, each with a fitting HTTP status code."""
from rest_framework import status
from rest_framework.exceptions import APIException


class AIServiceUnavailable(APIException):
    """Gemini is overloaded, out of quota or not reachable (503)."""

    status_code = status.HTTP_503_SERVICE_UNAVAILABLE
    default_detail = (
        'The AI service is currently overloaded or not reachable. '
        'Please try again in a moment.'
    )
    default_code = 'ai_service_unavailable'


class InvalidAIResponse(APIException):
    """Gemini answered, but not with a usable quiz (502)."""

    status_code = status.HTTP_502_BAD_GATEWAY
    default_detail = (
        'The AI service returned an incomplete quiz. Please try again.'
    )
    default_code = 'invalid_ai_response'


class AIRequestRejected(APIException):
    """Gemini rejected the request, e.g. because of an invalid API key."""

    status_code = status.HTTP_500_INTERNAL_SERVER_ERROR
    default_detail = (
        'The AI service rejected the request because of a server '
        'configuration problem. Please contact the administrator.'
    )
    default_code = 'ai_request_rejected'

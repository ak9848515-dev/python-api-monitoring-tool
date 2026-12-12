
from requests.exceptions import (
    ConnectionError,
    ConnectTimeout,
    ReadTimeout,
    Timeout,
)
from requests.exceptions import RequestException


def classify_request_error(exc: RequestException) -> dict:
    """Classify known request errors and return troubleshooting guidance."""

    message = str(exc).lower()

    if "name resolution" in message or "failed to resolve" in message:
        return {
            "category": "DNS_RESOLUTION_FAILURE",
            "explanation": "The API hostname could not be resolved.",
            "suggestions": [
                "Check the API hostname and URL spelling.",
                "Check DNS resolution.",
                "Verify internet connectivity."
            ]
        }

    if isinstance(exc, ConnectTimeout):
        return {
            "category": "CONNECTION_TIMEOUT",
            "explanation": "The connection to the API server timed out.",
            "suggestions": [
                "Check internet connectivity.",
                "Check server availability.",
                "Check firewall and network restrictions."
            ]
        }

    if isinstance(exc, ReadTimeout):
        return {
            "category": "READ_TIMEOUT",
            "explanation": "The server did not send a response within the allowed time.",
            "suggestions": [
                "Check API server response time.",
                "Check network latency.",
                "Retry after a short interval."
            ]
        }

    if isinstance(exc, ConnectionError):
        return {
            "category": "CONNECTION_ERROR",
            "explanation": "A connection to the API server could not be established.",
            "suggestions": [
                "Check whether the API service is running.",
                "Verify the destination URL and port.",
                "Check firewall or network access restrictions."
            ]
        }

    return {
        "category": "UNKNOWN_REQUEST_ERROR",
        "explanation": "An unexpected request error occurred.",
        "suggestions": [
            "Review the technical error details.",
            "Check network and API availability.",
            "Investigate further before deciding on a cause."
        ]
    }

import unittest

from requests.exceptions import (
    ConnectTimeout,
    ConnectionError,
    ReadTimeout,
    RequestException,
)

from api_monitor.error_guidance import classify_request_error


class ErrorGuidanceTests(unittest.TestCase):

    def test_connection_timeout(self):
        result = classify_request_error(ConnectTimeout("Connection timed out"))
        self.assertEqual(result["category"], "CONNECTION_TIMEOUT")

    def test_read_timeout(self):
        result = classify_request_error(ReadTimeout("Server response timed out"))
        self.assertEqual(result["category"], "READ_TIMEOUT")

    def test_connection_error(self):
        result = classify_request_error(ConnectionError("Connection refused"))
        self.assertEqual(result["category"], "CONNECTION_ERROR")

    def test_unknown_request_error(self):
        result = classify_request_error(RequestException("Unexpected failure"))
        self.assertEqual(result["category"], "UNKNOWN_REQUEST_ERROR")

    def test_dns_resolution_failure(self):
        result = classify_request_error(
            ConnectionError("Failed to resolve hostname")
        )
        self.assertEqual(result["category"], "DNS_RESOLUTION_FAILURE")


if __name__ == "__main__":
    unittest.main()

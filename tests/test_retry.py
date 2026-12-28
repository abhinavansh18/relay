import unittest
from unittest.mock import patch

import httpx

from relay.__main__ import request


class TransferRetries(unittest.TestCase):
    def send(self, statuses):
        responses = iter(statuses)
        transport = httpx.MockTransport(lambda req: httpx.Response(next(responses)))
        with httpx.Client(transport=transport) as client:
            return request(client, "GET", "https://relay.invalid/jobs")

    @patch("relay.__main__.time.sleep")
    def test_transient_response_marks_recovered_request(self, sleep):
        try:
            result = self.send([503, 200])
        except httpx.HTTPStatusError:
            self.fail("503 must be retried before giving up")
        self.assertTrue(result.extensions["retried"])
        sleep.assert_called_once()

    @patch("relay.__main__.time.sleep")
    def test_no_retry_on_permanent_error(self, sleep):
        with self.assertRaises(httpx.HTTPStatusError):
            self.send([404])
        sleep.assert_not_called()

    @patch("relay.__main__.time.sleep")
    def test_fifth_transient_failure_is_propagated(self, sleep):
        with self.assertRaises(httpx.HTTPStatusError):
            self.send([429] * 5)
        self.assertEqual(sleep.call_count, 4)

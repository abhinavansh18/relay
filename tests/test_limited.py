import unittest

from tests.limited import Pacer, RATE


class Pacing(unittest.TestCase):
    def test_parallel_uploads_share_capacity(self):
        pace = Pacer()
        self.assertEqual(pace.reserve(RATE, 1), 1)
        self.assertEqual(pace.reserve(RATE // 2, 1), 1.5)
        self.assertEqual(pace.reserve(RATE // 4, 2), 0.75)

    def test_idle_time_does_not_bank_capacity(self):
        pace = Pacer()
        pace.reserve(RATE, 1)
        self.assertEqual(pace.reserve(RATE, 10), 1)

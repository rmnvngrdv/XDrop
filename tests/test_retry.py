import unittest
from unittest.mock import Mock
from urllib.error import HTTPError

import media


class RetryTests(unittest.TestCase):
    def test_retry_budget_and_success(self):
        call = Mock(side_effect=[media.Transient("broken"), media.Transient("later", 12), "ok"])
        stop = Mock()
        stop.is_set.return_value = stop.wait.return_value = False
        self.assertEqual(media.with_retries(call, stop), "ok")
        self.assertEqual([c.args[0] for c in stop.wait.call_args_list], [2, 12])
        call = Mock(side_effect=media.Transient("broken"))
        self.assertRaises(media.Problem, media.with_retries, call, stop)
        self.assertEqual(call.call_count, 3)

    def test_interrupt_and_permanent_failures(self):
        stop = Mock()
        stop.is_set.return_value = False
        stop.wait.return_value = True
        call = Mock(side_effect=media.Transient("offline"))
        self.assertRaises(media.Cancelled, media.with_retries, call, stop)
        self.assertEqual(call.call_count, 1)
        for failure in (media.Problem("invalid"), media.Transient("throttled", 61)):
            call = Mock(side_effect=failure)
            self.assertRaises(media.Problem, media.with_retries, call, stop)
            self.assertEqual(call.call_count, 1)

    def test_retry_after(self):
        error = HTTPError("https://example.invalid",429,"rate",{"Retry-After":"45"},None)
        self.assertEqual(media.retry_after(error), 45)
        error.code = 404
        self.assertIsNone(media.retry_after(error))

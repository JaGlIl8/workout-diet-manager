import os
import unittest
from unittest.mock import patch

import db

UNAVAILABLE = Exception("Database 'learn' on server 'learn-sql' is not currently available. (40613)")


@patch.dict(os.environ, {"SQL_CONNECTION_STRING": "fake"})
@patch("db.time.sleep")
@patch("db.connect")
class GetConnTest(unittest.TestCase):
    def test_connects_on_first_try(self, connect, sleep):
        connect.return_value = "conn"
        self.assertEqual(db.get_conn(), "conn")
        sleep.assert_not_called()

    def test_retries_while_database_wakes_up(self, connect, sleep):
        connect.side_effect = [UNAVAILABLE, UNAVAILABLE, "conn"]
        self.assertEqual(db.get_conn(), "conn")
        self.assertEqual([c.args[0] for c in sleep.call_args_list], [2, 4])

    def test_other_errors_fail_immediately(self, connect, sleep):
        connect.side_effect = Exception("Login failed for user 'app'.")
        with self.assertRaises(Exception):
            db.get_conn()
        sleep.assert_not_called()

    def test_gives_up_after_all_retries(self, connect, sleep):
        connect.side_effect = UNAVAILABLE
        with self.assertRaises(Exception):
            db.get_conn()
        self.assertEqual(sleep.call_count, len(db.RETRY_DELAYS))
        self.assertEqual(connect.call_count, len(db.RETRY_DELAYS) + 1)

#!/usr/bin/env python3
"""
LESSON 11 - Testing Python code: unittest (built-in) and pytest (de-facto standard)
===================================================================================
Run with unittest:  python3 -m unittest lessons/11_testing.py -v
Run with pytest:    pip install pytest && pytest lessons/11_testing.py -v

C++ mapping:  unittest ~ GoogleTest (xUnit style classes)
              pytest   ~ plain functions + assert, fixtures, parametrize (very concise)

Our integration framework (test_framework/) is data-driven from Excel, but you
can also wrap it in pytest later - see the end of this file.
"""
import re
import unittest
from unittest import mock


# ---- code under test --------------------------------------------------------
def parse_status(reply: str) -> dict[str, str]:
    """'state=RUNNING clients=3' -> {'state': 'RUNNING', 'clients': '3'}"""
    if not reply.strip():
        raise ValueError("empty reply")
    return dict(re.findall(r"(\w+)=(\S+)", reply))


def get_remote_state(client) -> str:
    return parse_status(client.request("STATUS"))["state"]


# ---- unittest style ---------------------------------------------------------
class TestParseStatus(unittest.TestCase):
    def setUp(self):                         # runs before EACH test (SetUp in gtest)
        self.reply = "state=RUNNING clients=3"

    def test_parses_pairs(self):
        self.assertEqual(parse_status(self.reply), {"state": "RUNNING", "clients": "3"})

    def test_empty_raises(self):
        with self.assertRaises(ValueError):
            parse_status("   ")

    def test_many_inputs(self):
        for text, expected in [("a=1", {"a": "1"}), ("x", {})]:
            with self.subTest(text=text):    # each case reported separately
                self.assertEqual(parse_status(text), expected)

    def test_with_mock(self):
        # mock replaces real dependencies (like gmock)
        client = mock.Mock()
        client.request.return_value = "state=IDLE"
        self.assertEqual(get_remote_state(client), "IDLE")
        client.request.assert_called_once_with("STATUS")

    @mock.patch("time.sleep")                # patch a function for this test only
    def test_patch(self, fake_sleep):
        import time
        time.sleep(100)                      # returns instantly
        fake_sleep.assert_called_once_with(100)


# ---- pytest style (only active when pytest is installed) ---------------------
try:
    import pytest

    @pytest.fixture
    def reply():                             # fixture: injected by parameter name
        return "state=RUNNING clients=3"

    def test_pytest_simple(reply):
        assert parse_status(reply)["clients"] == "3"   # plain assert, rich failure output

    @pytest.mark.parametrize("text,expected", [
        ("a=1 b=2", {"a": "1", "b": "2"}),
        ("state=UP", {"state": "UP"}),
    ])
    def test_pytest_param(text, expected):
        assert parse_status(text) == expected

    def test_pytest_raises():
        with pytest.raises(ValueError, match="empty"):
            parse_status("")

    def test_tmp_path(tmp_path):             # built-in fixture: a fresh temp directory
        f = tmp_path / "out.txt"
        f.write_text("ok")
        assert f.read_text() == "ok"

except ImportError:
    pass

# Idea for later: drive the Excel test cases from pytest
#   cases = load_test_cases("tests.xlsx")
#   @pytest.mark.parametrize("tc", cases, ids=lambda c: c.test_id)
#   def test_integration(tc, tmp_path):
#       assert TestExecutor(tc, tmp_path).run().passed

if __name__ == "__main__":
    unittest.main(verbosity=2)

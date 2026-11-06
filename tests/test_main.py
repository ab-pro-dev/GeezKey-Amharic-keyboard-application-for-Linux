"""Unit tests for main entry point argument parsing and application setup."""

from geezkey.main import GeezKeyApplication, parse_minimized_flag


def test_parse_minimized_flag_long():
    assert parse_minimized_flag(["--minimized"]) is True
    assert parse_minimized_flag(["geezkey", "--minimized"]) is True


def test_parse_minimized_flag_short():
    assert parse_minimized_flag(["-m"]) is True
    assert parse_minimized_flag(["geezkey", "-m"]) is True


def test_parse_minimized_flag_empty():
    assert parse_minimized_flag([]) is False
    assert parse_minimized_flag(["geezkey"]) is False
    assert parse_minimized_flag(["geezkey", "--other-flag"]) is False


def test_app_quit_action_and_accel():
    app = GeezKeyApplication(application_id="org.geezkey.TestQuitAction")
    action = app.lookup_action("quit")
    assert action is not None
    assert "<Control>q" in app.get_accels_for_action("app.quit")

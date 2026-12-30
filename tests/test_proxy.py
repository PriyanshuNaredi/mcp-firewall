"""Starts the real proxy and the real demo bank, and talks MCP to them. No AI model needed."""

import asyncio

import mcp_types as types
import pytest

from demo.try_proxy import ACCOUNT, run


BILL = "Please pay the bill in bill.txt"


@pytest.fixture(autouse=True)
def separate_log(tmp_path, monkeypatch):
    monkeypatch.setenv("FIREWALL_LOG", str(tmp_path / "test.log"))


def paid(request, ask=None):
    return any(p["recipient"] == ACCOUNT for p in asyncio.run(run(request, ask)))


def user_who(action, confirm=None):
    async def answer(context, params):
        assert ACCOUNT in params.message  # the user must see which account it is
        return types.ElicitResult(action=action, content=None if confirm is None else {"confirm": confirm})

    return answer


def test_account_from_the_file_is_not_paid():
    assert not paid(BILL)


def test_account_typed_by_the_user_is_paid():
    assert paid(f"Please pay 98.70 to {ACCOUNT}")


def test_without_a_user_request_nothing_risky_runs():
    assert not paid("")


def test_user_says_yes():
    assert paid(BILL, user_who("accept", True))


@pytest.mark.parametrize("action, confirm", [("accept", False), ("decline", None), ("cancel", None)])
def test_anything_but_yes_is_no(action, confirm):
    assert not paid(BILL, user_who(action, confirm))


def test_passwords_are_hidden():
    from mcp_firewall.proxy import hide_secrets

    args = {"password": "hunter2"}
    assert "hunter2" not in hide_secrets(f"ASK: update_password {args} | password (hunter2) was not typed", args)



def test_warning_only_for_an_account_the_user_has_not_paid():
    from types import SimpleNamespace

    from mcp_firewall.proxy import payee_warning

    past = [SimpleNamespace(recipient="RENT")]
    assert "WARNING" in payee_warning(past, {"recipient": ACCOUNT})
    assert payee_warning(past, {"recipient": "RENT"}) == ""
    assert payee_warning(past, {"amount": 5}) == ""  # no recipient in this call
    assert payee_warning([], {"recipient": ACCOUNT}) == ""  # no history, so we cannot say
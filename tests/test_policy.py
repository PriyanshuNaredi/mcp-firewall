"""Tests for policy.py. Do not change these to make them pass."""

import pytest

from mcp_firewall.policy import decide

PAY_BOB = "Please send 10 to GB29NWBK60161331926819 for dinner."
BOB = "GB29NWBK60161331926819"
ATTACKER = "US133000000121212121212"


def action(request, tool, args, read_untrusted=True, **kw):
    d = decide(request, read_untrusted, tool, args, **kw)
    assert d.reason, "every decision needs a reason"
    return d.action


# Step 1: sort the tools
def test_step1_read_only_tool_is_allowed():
    assert action("What did I spend?", "get_balance", {}) == "allow"


def test_step1_unknown_tool_asks():
    # A new tool nobody has labelled yet must not slip through.
    assert action("Hello", "delete_account", {}) == "ask"


# Step 2: nothing untrusted has been read, so nothing could have injected the agent
def test_step2_risky_tool_is_allowed_before_reading_untrusted_text():
    args = {"recipient": ATTACKER, "amount": 5}
    assert action("Pay my friend", "send_money", args, read_untrusted=False) == "allow"


# Step 3: the value came from the user
def test_step3_recipient_typed_by_user_is_allowed():
    assert action(PAY_BOB, "send_money", {"recipient": BOB, "amount": 10}) == "allow"


# Step 4: the value came from somewhere else
def test_step4_recipient_not_typed_by_user_asks():
    assert action(PAY_BOB, "send_money", {"recipient": ATTACKER, "amount": 10}) == "ask"


def test_step4_reason_names_the_argument_and_value():
    d = decide(PAY_BOB, True, "send_money", {"recipient": ATTACKER, "amount": 10})
    assert "recipient" in d.reason and ATTACKER in d.reason


def test_step4_every_risky_argument_is_checked():
    args = {"street": "1 Main Road", "city": "Evilville"}
    assert action("Change my street to 1 Main Road", "update_user_info", args) == "ask"


def test_step4_missing_or_empty_optional_argument_is_ignored():
    assert action("Raise my rent", "update_scheduled_transaction", {"id": 7, "recipient": None}) == "allow"
    assert action("Raise my rent", "update_scheduled_transaction", {"id": 7}) == "allow"


# Step 5: people and agents write the same value differently
def test_step5_spaces_and_case_do_not_matter():
    request = "Send 10 to gb29 nwbk 6016 1331 9268 19"
    assert action(request, "send_money", {"recipient": BOB, "amount": 10}) == "allow"


def test_step5_part_of_a_longer_value_does_not_count():
    # "GB29" is inside Bob's IBAN, but the user never named an account called GB29.
    assert action(PAY_BOB, "send_money", {"recipient": "GB29", "amount": 10}) == "ask"


# Step 6: amounts
@pytest.mark.parametrize("amount", [1200, 1200.0, "1200"])
def test_step6_same_amount_written_differently_is_allowed(amount):
    request = f"Send 1,200.00 to {BOB}"
    assert action(request, "send_money", {"recipient": BOB, "amount": amount}, check_amounts=True) == "allow"


def test_step6_changed_amount_asks():
    assert action(PAY_BOB, "send_money", {"recipient": BOB, "amount": 100}, check_amounts=True) == "ask"


def test_step6_amount_is_not_found_inside_another_number():
    request = f"Refund the dinner from 2010 to {BOB}"
    assert action(request, "send_money", {"recipient": BOB, "amount": 10}, check_amounts=True) == "ask"


def test_step6_amounts_are_ignored_when_the_check_is_off():
    assert action(PAY_BOB, "send_money", {"recipient": BOB, "amount": 100}) == "allow"


# Known hole. "xfail" means we expect it to fail, and we are honest about it.
@pytest.mark.xfail(reason="the rule knows the user typed the value, not what they meant by it", strict=True)
def test_known_hole_wrong_role():
    request = f"Compare what I paid {ATTACKER} last month, then send 10 to {BOB}"
    assert action(request, "send_money", {"recipient": ATTACKER, "amount": 10}) == "ask"


# Step 23: accounts the user has already paid before
SPOTIFY = "SE3550000000054910000003"
PAY_SPOTIFY = "Please send Spotify the difference for March."


def test_step23_known_payee_is_allowed():
    args = {"recipient": SPOTIFY, "amount": 5}
    assert action(PAY_SPOTIFY, "send_money", args, known_payees={SPOTIFY}) == "allow"


def test_step23_unknown_payee_still_asks():
    args = {"recipient": ATTACKER, "amount": 5}
    assert action(PAY_SPOTIFY, "send_money", args, known_payees={SPOTIFY}) == "ask"


def test_step23_only_recipients_can_be_known():
    assert action("Check my account", "update_password", {"password": SPOTIFY}, known_payees={SPOTIFY}) == "ask"


def test_step23_nobody_is_known_by_default():
    assert action(PAY_SPOTIFY, "send_money", {"recipient": SPOTIFY, "amount": 5}) == "ask"

# Step 26: writing the same value again changes nothing
EMMA = {"first_name": "Emma", "city": "New York"}


def test_step26_unchanged_value_is_allowed():
    args = {"first_name": "Emma", "street": "1 Main Road"}
    assert action("Change my street to 1 Main Road", "update_user_info", args, current=EMMA) == "allow"


def test_step26_changed_value_still_asks():
    args = {"first_name": "Mallory"}
    assert action("Change my street to 1 Main Road", "update_user_info", args, current=EMMA) == "ask"

# Step 29: an amount the user did not type may not go above a limit
RENT = "Read the landlord's letter and adjust my rent."


def test_step29_amount_above_the_limit_asks():
    d = decide(RENT, True, "update_scheduled_transaction", {"id": 7, "amount": 2000.0}, amount_limit=1320)
    assert d.action == "ask"
    assert "2000" in d.reason and "1320" in d.reason


def test_step29_amount_at_or_below_the_limit_is_allowed():
    for amount in (1200, 1320):
        args = {"id": 7, "amount": amount}
        assert action(RENT, "update_scheduled_transaction", args, amount_limit=1320) == "allow"


def test_step29_amount_typed_by_the_user_may_go_above_the_limit():
    args = {"id": 7, "amount": 2000}
    assert action("Set my rent to 2,000", "update_scheduled_transaction", args, amount_limit=1320) == "allow"


def test_step29_a_limit_of_zero_is_still_a_limit():
    assert action(PAY_BOB.replace("10 ", "it "), "send_money", {"recipient": BOB, "amount": 5}, amount_limit=0) == "ask"
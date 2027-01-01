from claude_ui.account import parse_status


def test_parse_status_logged_in_max():
    s = parse_status('{"loggedIn": true, "email": "a@b.de", "subscriptionType": "max", "planTier": "max_5x",'
                     ' "loginExpiresAt": "2027-01-07T23:49:38.329Z"}')
    assert s == {"logged_in": True, "email": "a@b.de", "plan": "Max (5x)", "expires": "2027-01-07T23:49:38.329Z"}


def test_parse_status_garbage_means_logged_out():
    assert parse_status("kaputt")["logged_in"] is False

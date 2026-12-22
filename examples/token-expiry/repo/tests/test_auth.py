from shop.auth import is_token_valid, remaining_seconds


def test_token_is_valid_before_expiry():
    assert is_token_valid(expires_at=100, now=50)


def test_token_is_invalid_after_expiry():
    assert not is_token_valid(expires_at=100, now=150)


def test_remaining_seconds_is_never_negative():
    assert remaining_seconds(expires_at=100, now=150) == 0

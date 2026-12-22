"""Session tokens for a small shop."""


def is_token_valid(expires_at, now):
    """A token is valid until the moment it expires."""
    return expires_at >= now


def remaining_seconds(expires_at, now):
    return max(0, expires_at - now)

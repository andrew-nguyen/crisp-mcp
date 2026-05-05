from crisp_mcp.errors import CrispAPIError, format_safe_error


def test_api_error_string_omits_known_secrets():
    error = CrispAPIError(
        status_code=403,
        reason="invalid_session",
        detail="Authorization: Basic abc123 token-id token-key",
        secrets=("token-id", "token-key", "abc123"),
    )

    rendered = str(error)

    assert "invalid_session" in rendered
    assert "token-id" not in rendered
    assert "token-key" not in rendered
    assert "abc123" not in rendered
    assert "Basic" not in rendered


def test_format_safe_error_masks_nested_secret_values():
    rendered = format_safe_error(
        {
            "reason": "invalid_data",
            "token": "token-key",
            "nested": {"authorization": "Basic abc123"},
        },
        secrets=("token-key",),
    )

    assert "invalid_data" in rendered
    assert "token-key" not in rendered
    assert "Basic" not in rendered
    assert "abc123" not in rendered

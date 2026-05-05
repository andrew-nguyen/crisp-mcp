import pytest

from crisp_mcp.catalog import (
    CATALOG,
    CatalogError,
    EndpointSafety,
    filter_operations,
    get_operation,
    interpolate_operation_path,
    validate_operation_call,
)


def test_catalog_contains_current_website_tier_operations():
    assert len(CATALOG) == 152
    assert get_operation("get.a.website").path_template == "/website/{website_id}"
    assert (
        get_operation("send.a.message.in.conversation").path_template
        == "/website/{website_id}/conversation/{session_id}/message"
    )
    assert get_operation("roll.verify.key").safety == EndpointSafety.DESTRUCTIVE


def test_catalog_entries_are_unique_and_complete():
    operation_ids = [endpoint.operation_id for endpoint in CATALOG]

    assert len(operation_ids) == len(set(operation_ids))
    for endpoint in CATALOG:
        assert endpoint.operation_id
        assert endpoint.method
        assert endpoint.path_template
        assert endpoint.source_url.startswith(
            "https://docs.crisp.chat/references/rest-api/v1/"
        )
        assert "website" in endpoint.tiers
        assert endpoint.safety in set(EndpointSafety)


def test_catalog_excludes_user_only_and_plugin_only_operations():
    for endpoint in CATALOG:
        assert endpoint.tiers != ("user",)
        assert endpoint.tiers != ("plugin",)


def test_delete_and_high_impact_operations_are_destructive():
    high_impact_terms = (
        "purge",
        "unsubscribe",
        "block",
        "remove",
        "delete",
        "abort",
        "roll",
        "dispatch",
    )

    for endpoint in CATALOG:
        normalized = f"{endpoint.operation_id} {endpoint.summary}".lower()
        if endpoint.method == "DELETE" or (
            endpoint.method not in {"GET", "HEAD"}
            and any(term in normalized for term in high_impact_terms)
        ):
            assert endpoint.safety == EndpointSafety.DESTRUCTIVE


def test_filter_operations_supports_method_tag_safety_and_starred():
    reads = filter_operations(method="GET", safety=EndpointSafety.READ)
    conversations = filter_operations(tag="conversation")
    starred = filter_operations(starred=True)

    assert reads
    assert all(endpoint.method == "GET" for endpoint in reads)
    assert all(endpoint.safety == EndpointSafety.READ for endpoint in reads)
    assert get_operation("list.conversations") in conversations
    assert get_operation("list.conversations") in starred


def test_validate_operation_call_rejects_unknown_missing_and_wrong_safety():
    endpoint = validate_operation_call(
        "get.a.website",
        expected_safety=EndpointSafety.READ,
        path_params={"website_id": "site/id"},
    )

    assert endpoint.operation_id == "get.a.website"
    assert (
        interpolate_operation_path(endpoint, {"website_id": "site/id"})
        == "/website/site%2Fid"
    )

    with pytest.raises(CatalogError, match="Unknown Crisp operation"):
        validate_operation_call(
            "missing.operation",
            expected_safety=EndpointSafety.READ,
            path_params={},
        )

    with pytest.raises(CatalogError, match="Missing path parameter"):
        validate_operation_call(
            "get.a.website",
            expected_safety=EndpointSafety.READ,
            path_params={},
        )

    with pytest.raises(CatalogError, match="requires destructive"):
        validate_operation_call(
            "roll.verify.key",
            expected_safety=EndpointSafety.WRITE,
            path_params={"website_id": "website-id"},
        )

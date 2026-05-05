import pytest

from crisp_mcp.catalog import (
    CATALOG,
    CatalogError,
    EndpointSafety,
    filter_operations,
    get_operation,
    get_query_parameter_specs,
    interpolate_operation_path,
    validate_operation_call,
    validate_operation_query,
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


@pytest.mark.parametrize(
    "operation_id",
    ["list.conversations", "list.people.profiles"],
)
def test_query_parameter_specs_include_per_page_bounds(operation_id):
    specs = get_query_parameter_specs(get_operation(operation_id))

    assert specs["per_page"] == {
        "type": "integer",
        "minimum": 20,
        "maximum": 50,
        "default": 20,
        "allowed_values": None,
        "description": "Crisp page size. Omit for the default page size.",
    }


def test_validate_operation_query_normalizes_integer_strings():
    endpoint = get_operation("list.conversations")

    assert validate_operation_query(endpoint, {"per_page": "20"}) == {"per_page": 20}
    assert validate_operation_query(endpoint, {"per_page": 50}) == {"per_page": 50}
    assert validate_operation_query(endpoint, None) is None


def test_validate_operation_query_rejects_unknown_non_numeric_and_range_errors():
    endpoint = get_operation("list.conversations")

    with pytest.raises(CatalogError, match="Unknown query parameter.*surprise"):
        validate_operation_query(endpoint, {"surprise": "x"})

    with pytest.raises(CatalogError, match="list.conversations.*per_page.*20..50.*5"):
        validate_operation_query(endpoint, {"per_page": 5})

    with pytest.raises(CatalogError, match="list.conversations.*per_page.*20..50.*51"):
        validate_operation_query(endpoint, {"per_page": 51})

    with pytest.raises(CatalogError, match="per_page.*integer.*many"):
        validate_operation_query(endpoint, {"per_page": "many"})

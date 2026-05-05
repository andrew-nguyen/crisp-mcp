import os


_REQUIRED_ENV_DEFAULTS = {
    "CRISP_TOKEN_ID": "test-token-id",
    "CRISP_TOKEN_KEY": "test-token-key",
    "CRISP_WEBSITE_ID": "test-website-id",
}
_SET_FOR_COLLECTION: set[str] = set()


def pytest_configure():
    for name, value in _REQUIRED_ENV_DEFAULTS.items():
        if name not in os.environ:
            os.environ[name] = value
            _SET_FOR_COLLECTION.add(name)


def pytest_collection_finish(session):
    for name in _SET_FOR_COLLECTION:
        if os.environ.get(name) == _REQUIRED_ENV_DEFAULTS[name]:
            del os.environ[name]

"""Pick the provider named in AUTOLAB_PROVIDER."""

from app.core.config import get_settings
from app.providers.api import ApiProvider
from app.providers.local import LocalProvider
from app.providers.mock import MockProvider


def get_provider():
    name = get_settings().provider.strip().lower()
    if name == "api":
        return ApiProvider()
    if name == "local":
        return LocalProvider()
    if name == "mock":
        return MockProvider()
    raise ValueError(f"Unsupported provider {name!r}; choose 'mock', 'local', or 'api'.")

import pytest
from pydantic import ValidationError

from app.core.config import Settings


def test_empty_rahulcoolgram_key_is_refused():
    with pytest.raises(ValidationError, match="must not be empty"):
        Settings(_env_file=None, rahulcoolgram_api_key="")


def test_development_key_is_refused_outside_dev_and_test():
    with pytest.raises(ValidationError, match="public development key"):
        Settings(_env_file=None, environment="production", rahulcoolgram_api_key="dev-secret")


def test_secret_key_is_accepted_outside_dev_and_test():
    settings = Settings(
        _env_file=None, environment="production", rahulcoolgram_api_key="a-long-random-secret"
    )

    assert settings.rahulcoolgram_api_key == "a-long-random-secret"


def test_development_key_is_accepted_in_dev():
    settings = Settings(_env_file=None, environment="dev", rahulcoolgram_api_key="dev-secret")

    assert settings.environment == "dev"

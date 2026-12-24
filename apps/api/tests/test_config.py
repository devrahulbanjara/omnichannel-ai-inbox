import pytest
from pydantic import ValidationError

from app.core.config import Settings

SECRETS = {
    "rahulcoolgram_api_key": "a-long-random-secret",
    "rahulcoolgram_webhook_secret": "a-long-random-secret",
    "wallet_api_key": "a-long-random-secret",
    "wallet_webhook_secret": "a-long-random-secret",
}


@pytest.mark.parametrize("name", list(SECRETS))
def test_empty_secret_is_refused(name):
    with pytest.raises(ValidationError, match="at least 1 character"):
        Settings(_env_file=None, **{name: ""})


@pytest.mark.parametrize("environment", ["production", "staging"])
def test_development_secrets_are_refused_outside_dev_and_test(environment):
    with pytest.raises(ValidationError, match="development value"):
        Settings(_env_file=None, environment=environment, secure_cookies=True)


def test_insecure_cookies_are_refused_outside_dev_and_test():
    with pytest.raises(ValidationError, match="SECURE_COOKIES"):
        Settings(_env_file=None, environment="production", **SECRETS)


def test_real_secrets_are_accepted_outside_dev_and_test():
    settings = Settings(_env_file=None, environment="production", secure_cookies=True, **SECRETS)

    assert settings.rahulcoolgram_api_key == "a-long-random-secret"


def test_development_secrets_are_accepted_in_dev():
    assert Settings(_env_file=None, environment="dev").environment == "dev"

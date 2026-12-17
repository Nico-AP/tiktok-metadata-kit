"""The retry policy's pauses and checks."""

import pytest

from tiktok_metadata_kit.scraper import RetryPolicy


def test_defaults() -> None:
    policy = RetryPolicy()
    assert [policy.retry_delay(retry) for retry in range(3)] == [2.0, 4.0, 8.0]
    assert [policy.cooldown_delay(pause) for pause in range(5)] == [
        60.0,
        120.0,
        240.0,
        480.0,
        600.0,
    ]


def test_cooldown_follows_retry_after_within_limits() -> None:
    policy = RetryPolicy(cooldown=60, max_cooldown=600)
    assert policy.cooldown_delay(0, retry_after=300) == 300
    assert policy.cooldown_delay(0, retry_after=10) == 60
    assert policy.cooldown_delay(0, retry_after=5000) == 600


@pytest.mark.parametrize(
    "settings",
    [
        {"retries": -1},
        {"retry_wait": -1},
        {"cooldown": -1},
        {"max_cooldown": -1},
        {"max_cooldowns": -1},
        {"max_failures": 0},
    ],
)
def test_invalid_settings(settings: dict[str, float]) -> None:
    with pytest.raises(ValueError, match="must"):
        RetryPolicy(**settings)  # type: ignore[arg-type]

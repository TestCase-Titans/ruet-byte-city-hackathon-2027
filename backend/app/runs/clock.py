"""City time for a run. Never the computer's clock alone (risk R12).

City time = the latest city time we saw + real time since then ÷ seconds per city minute.
"""

from datetime import UTC, datetime, timedelta

from app.models import Run


def city_now(run: Run, real_now: datetime | None = None) -> datetime | None:
    if run.clock_city_at is None or run.clock_real_at is None:
        return None
    real_now = real_now or datetime.now(UTC)
    seconds_per_minute = run.seconds_per_minute or 9
    elapsed_real = (real_now - run.clock_real_at).total_seconds()
    return run.clock_city_at + timedelta(minutes=max(0.0, elapsed_real) / seconds_per_minute)


def city_minutes_to_real_seconds(run: Run, minutes: float) -> float:
    return minutes * (run.seconds_per_minute or 9)

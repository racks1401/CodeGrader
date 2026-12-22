from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
import math

from app.models import Submission


class HardCutoffExceededError(Exception):
    pass


def _to_utc(dt: datetime | None) -> datetime | None:
    if dt is None:
        return None
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


@dataclass
class LatePenaltyResult:
    is_late: bool
    late_days: int
    penalty_pct: float
    final_score: float


def ensure_before_cutoff(hard_cutoff_at: datetime | None, submitted_at: datetime) -> None:
    cutoff_utc = _to_utc(hard_cutoff_at)
    if cutoff_utc is not None and _to_utc(submitted_at) > cutoff_utc:
        raise HardCutoffExceededError(
            f"Submissions closed on {cutoff_utc.strftime('%d %b %Y at %H:%M')} UTC"
        )


def compute_late_penalty(
    due_at: datetime | None,
    grace_minutes: int,
    late_penalty_per_day_pct: float,
    hard_cutoff_at: datetime | None,
    submitted_at: datetime,
    raw_score: float,
) -> LatePenaltyResult:
    sub_utc = _to_utc(submitted_at)
    due_utc = _to_utc(due_at)
    ensure_before_cutoff(hard_cutoff_at, submitted_at)

    if due_utc is None:
        return LatePenaltyResult(
            is_late=False,
            late_days=0,
            penalty_pct=0.0,
            final_score=round(raw_score, 2),
        )

    effective_due = due_utc + timedelta(minutes=max(0, grace_minutes))
    if sub_utc <= effective_due:
        return LatePenaltyResult(
            is_late=False,
            late_days=0,
            penalty_pct=0.0,
            final_score=round(raw_score, 2),
        )

    seconds_late = (sub_utc - effective_due).total_seconds()
    late_days = max(1, math.ceil(seconds_late / 86400.0))
    penalty_pct = min(100.0, max(0.0, round(late_days * max(0.0, late_penalty_per_day_pct), 2)))
    final_score = round(raw_score * (1.0 - penalty_pct / 100.0), 2)
    return LatePenaltyResult(
        is_late=True,
        late_days=late_days,
        penalty_pct=penalty_pct,
        final_score=final_score,
    )


def compute_effective_score(submission: Submission) -> float:
    if submission.override_score is not None:
        return round(submission.override_score, 2)
    return round(max(0.0, submission.final_score + submission.manual_adjustment_points), 2)

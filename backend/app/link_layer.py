"""Optional link telemetry contract; no score or fault-location inference."""
from datetime import datetime
from math import isclose
from typing import Annotated, Literal

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, StrictBool, field_validator, model_validator


Counter = Annotated[int, Field(strict=True, ge=0, le=2**64 - 1)]
Positive = Annotated[float, Field(strict=True, gt=0, allow_inf_nan=False)]


class LinkCounters(BaseModel):
    model_config = ConfigDict(extra="forbid")

    rx_packets: Counter | None = None
    tx_packets: Counter | None = None
    rx_errors: Counter | None = None
    tx_errors: Counter | None = None
    rx_dropped: Counter | None = None
    tx_dropped: Counter | None = None


class LinkLayerMetrics(BaseModel):
    model_config = ConfigDict(extra="forbid")

    contract_version: Literal["link-layer-v1"]
    interface: Annotated[str, Field(strict=True, min_length=1, max_length=64, pattern=r"^\S+$")] | None = None
    status: Literal["ok", "partial", "error", "skipped"]
    sample_started_at: AwareDatetime | None = None
    sample_finished_at: AwareDatetime | None = None
    duration_seconds: Positive | None = None
    carrier: StrictBool | None = None
    operstate: Literal["up", "down", "dormant", "unknown", "notpresent", "lowerlayerdown", "testing"] | None = None
    speed_mbps: Positive | None = None
    duplex: Literal["full", "half", "unknown"] | None = None
    counters_before: LinkCounters | None = None
    counters_after: LinkCounters | None = None
    counters_delta: LinkCounters | None = None
    counter_interval_valid: StrictBool | None = None
    counter_invalid_reason: Annotated[str, Field(strict=True, min_length=1, max_length=256)] | None = None

    @field_validator("counter_invalid_reason")
    @classmethod
    def meaningful_reason(cls, value):
        if value is not None and not value.strip():
            raise ValueError("counter_invalid_reason must explain the invalid interval")
        return value

    @field_validator("sample_started_at", "sample_finished_at", mode="before")
    @classmethod
    def iso_timestamp(cls, value):
        if value is not None and not isinstance(value, (str, datetime)):
            raise ValueError("sample timestamps must be timezone-aware ISO-8601 strings")
        return value

    @model_validator(mode="after")
    def validate_interval(self):
        before = self.counters_before or LinkCounters()
        after = self.counters_after or LinkCounters()
        delta = self.counters_delta or LinkCounters()
        if self.counter_invalid_reason is not None and not self.counter_invalid_reason.strip():
            raise ValueError("counter_invalid_reason must not be blank")
        if self.status in ("error", "skipped"):
            observations = [self.carrier, self.operstate, self.speed_mbps, self.duplex]
            observations += [value for counts in (before, after, delta) for value in counts.model_dump().values()]
            if any(value is not None for value in observations):
                raise ValueError("failed/skipped link observations must be null; use partial for measured subsets")
            if self.status == "skipped" and any(value is not None for value in (self.sample_started_at, self.sample_finished_at, self.duration_seconds)):
                raise ValueError("skipped link sample has no measured times")
            self.counter_interval_valid = False if self.status == "error" else None
            self.counter_invalid_reason = self.counter_invalid_reason or ("collector_error" if self.status == "error" else "skipped")
            self.counters_delta = None
            return self

        pairs = [(getattr(before, field), getattr(after, field)) for field in LinkCounters.model_fields]
        decreased = any(start is not None and finish is not None and finish < start for start, finish in pairs)
        elapsed = (self.sample_finished_at - self.sample_started_at).total_seconds() if self.sample_started_at and self.sample_finished_at else None
        timing_valid = elapsed is not None and elapsed > 0 and self.duration_seconds is not None and isclose(elapsed, self.duration_seconds, rel_tol=0, abs_tol=0.01)
        inconsistent_timing = elapsed is not None and (elapsed <= 0 or (self.duration_seconds is not None and not timing_valid))
        detected = "counter_decreased" if decreased else "invalid_timing" if inconsistent_timing else None
        if self.counter_interval_valid is True and not timing_valid:
            detected = detected or "incomplete_interval"
        if self.counter_interval_valid is True and not any(start is not None and finish is not None for start, finish in pairs):
            detected = detected or "no_counter_pair"
        if self.counter_interval_valid is True and not self.interface:
            detected = detected or "interface_unidentified"
        if detected:
            self.counter_interval_valid = False
            self.counter_invalid_reason = self.counter_invalid_reason or detected
        if self.counter_interval_valid is not True:
            self.counters_delta = None
            if self.counter_interval_valid is False and self.counter_invalid_reason is None:
                raise ValueError("an invalid counter interval requires counter_invalid_reason")
            return self
        if self.counter_invalid_reason is not None:
            raise ValueError("a valid counter interval cannot have an invalid reason")
        for field in LinkCounters.model_fields:
            start, finish, difference = getattr(before, field), getattr(after, field), getattr(delta, field)
            if difference is None:
                continue
            if start is None or finish is None:
                raise ValueError(f"{field} delta requires both before and after counters")
            if difference != finish - start:
                raise ValueError(f"{field} delta must equal after minus before")
        return self

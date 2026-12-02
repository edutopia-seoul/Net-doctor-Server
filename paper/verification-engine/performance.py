"""Read-only, versioned LAB evaluation; never feeds the legacy severity guard."""
import hashlib
import json
from functools import lru_cache
from math import isfinite
from pathlib import Path
from typing import Literal

import yaml
from pydantic import BaseModel, ConfigDict, Field


class PerformancePolicy(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)
    policy_version: str
    mode: Literal["LAB"]
    min_duration_seconds: float = Field(gt=0)
    min_udp_packets: int = Field(gt=0)
    min_udp_lost_packets: int = Field(ge=1)
    supported_streams: Literal[1]
    direction: Literal["agent_to_target"]
    receiver_target_min_ratio: float = Field(gt=0, le=1)
    udp_loss_warning_pct: float = Field(ge=0, le=100)
    udp_jitter_warning_ms: float = Field(ge=0)
    tcp_retransmits_warning_count: None


RuleState = Literal["NO_VIOLATION", "DEGRADED", "INSUFFICIENT_DATA", "UNKNOWN_CONFIGURATION",
                    "SKIPPED", "TEST_ERROR", "LOW_SAMPLE", "POLICY_DISABLED", "SUPPRESSED_DUPLICATE"]


class PerformanceRule(BaseModel):
    code: str
    state: RuleState
    unit: str
    value: float | None = None
    threshold: dict
    evidence: dict
    missing_fields: list[str]
    reason: str
    recommendation: str
    cause_group: str


class ProtocolPerformance(BaseModel):
    execution_status: str
    quality: str
    observed: dict
    configured: dict
    derived: dict
    rules: list[PerformanceRule]


class PerformanceOut(BaseModel):
    measurement_id: int | None = None
    policy_version: str
    policy_hash: str
    policy_snapshot: dict
    mode: Literal["LAB"] = "LAB"
    computed_on_read: bool = True
    status: str
    quality: str
    tcp: ProtocolPerformance
    udp: ProtocolPerformance
    findings: list[str]
    limitations: list[str]


@lru_cache(maxsize=1)
def load_performance_policy() -> PerformancePolicy:
    return PerformancePolicy.model_validate(yaml.safe_load(Path(__file__).with_name("iperf_rules.yaml").read_text()))


OBSERVED = {
    "tcp": ("sender_mbps", "receiver_mbps", "retransmits", "duration_seconds"),
    "udp": ("sender_mbps", "receiver_mbps", "jitter_ms", "loss_pct", "lost_packets", "total_packets", "receiver_packets", "duration_seconds"),
}
CONFIGURED = ("target_mbps", "requested_duration_seconds", "streams")


def number(value):
    return value if isinstance(value, (int, float)) and not isinstance(value, bool) and isfinite(value) and value >= 0 else None


def evaluate_performance(measurement: dict, measurement_id: int | None = None,
                         policy: PerformancePolicy | None = None) -> PerformanceOut:
    policy = policy or load_performance_policy()
    snapshot = policy.model_dump(mode="json")
    digest = hashlib.sha256(json.dumps(snapshot, sort_keys=True, separators=(",", ":")).encode()).hexdigest()
    t = measurement.get("metrics", {}).get("throughput") or {}
    target = measurement.get("target_profile") or {}
    protocols = {}
    for protocol in ("tcp", "udp"):
        execution = t.get(f"{protocol}_test_status") or ("unknown" if t else "not_measured")
        observed = {key: number(t.get(f"{protocol}_{key}")) for key in OBSERVED[protocol]}
        if observed["receiver_mbps"] is None:
            observed["receiver_mbps"] = number(t.get(f"{protocol}_mbps"))
        # Stored legacy failures must not turn into valid numeric samples.
        if execution in ("error", "timeout", "skipped"):
            observed = dict.fromkeys(OBSERVED[protocol])
        configured = {key: t.get(f"{protocol}_{key}") for key in CONFIGURED}
        configured.update(target=target.get("iperf_host"), port=target.get("iperf_port"),
                          direction=t.get("test_direction"), iperf_version=t.get("iperf_version"))
        if protocol == "udp":
            configured["datagram_bytes"] = t.get("udp_datagram_bytes")
        receiver, rate = observed["receiver_mbps"], number(configured["target_mbps"])
        ratio = receiver / rate if receiver is not None and rate and execution == "ok" else None
        derived = {"receiver_target_ratio": ratio}
        shared_missing = [key for key in ("target", "port", "iperf_version") if not configured[key]]
        if configured["direction"] != policy.direction:
            shared_missing.append("direction")
        if configured["streams"] != policy.supported_streams:
            shared_missing.append("streams (single-stream profile required)")
        if t.get("iperf_contract_version") != "iperf-summary-v1":
            shared_missing.append("iperf_contract_version")

        def rule(code, unit, value, threshold, required, group, recommendation, disabled=False):
            missing = [key for key in required if observed.get(key) is None]
            config_missing = shared_missing.copy()
            duration = observed["duration_seconds"]
            short = duration is not None and duration < policy.min_duration_seconds
            low_packets = protocol == "udp" and observed.get("total_packets") is not None and observed["total_packets"] < policy.min_udp_packets
            if execution == "skipped":
                state, reason = "SKIPPED", "시험이 실행되지 않았습니다."
            elif execution in ("error", "timeout"):
                state, reason = "TEST_ERROR", "시험/수집 실패이며 성능 저하나 손실률로 해석하지 않습니다."
            elif execution != "ok" or config_missing:
                state, reason = "UNKNOWN_CONFIGURATION", "시험 상태 또는 지원하는 시험 설정을 확인할 수 없습니다."
            elif missing or value is None:
                state, reason = "INSUFFICIENT_DATA", "평가에 필요한 실측값이 부족합니다."
            elif short or low_packets:
                state, reason = "LOW_SAMPLE", "최소 시험 시간 또는 패킷 수에 미달하여 평가를 보류합니다."
            elif disabled:
                state, reason = "POLICY_DISABLED", "재전송 횟수는 표시하되 정상 baseline 부족으로 높음 판정은 비활성입니다."
            else:
                violated = value < threshold["value"] if threshold["operator"] == "<" else value > threshold["value"]
                if code == "IPERF_UDP_PACKET_LOSS_HIGH":
                    violated = violated and observed["lost_packets"] >= policy.min_udp_lost_packets
                state = "DEGRADED" if violated else "NO_VIOLATION"
                reason = "LAB 기준에서 성능 저하가 관측되었습니다." if violated else "이 시험에서 LAB 기준 위반은 관측되지 않았습니다."
            return PerformanceRule(code=code, state=state, unit=unit, value=value, threshold=threshold,
                evidence=observed.copy(), missing_fields=missing + config_missing, reason=reason,
                recommendation=recommendation, cause_group=group)

        prefix = protocol.upper()
        rules = [rule(f"IPERF_{prefix}_THROUGHPUT_BELOW_TARGET", "ratio", ratio,
            {"operator": "<", "value": policy.receiver_target_min_ratio}, ["receiver_mbps", "duration_seconds"] + (["total_packets"] if protocol == "udp" else []),
            "UDP_DELIVERY" if protocol == "udp" else "TCP_DELIVERY", "같은 목표 전송률·방향·시간·stream 조건으로 반복 측정하세요.")]
        # Target is required for target-ratio evaluation, never filled from sender.
        if not rate and execution == "ok":
            rules[0].state = "UNKNOWN_CONFIGURATION"
            rules[0].missing_fields.append("target_mbps")
            rules[0].reason = "설정 송신 목표를 알 수 없어 수신/목표 비율을 평가하지 않습니다."
        if protocol == "tcp":
            rules.append(rule("IPERF_TCP_RETRANSMITS_ELEVATED", "count", observed["retransmits"],
                {"operator": "disabled", "value": None}, ["retransmits", "duration_seconds"],
                "TCP_RELIABILITY", "재전송 횟수와 TShark 재전송률을 구분하고 동일 조건의 반복 baseline을 확보하세요.", disabled=True))
        else:
            for code, key, limit, group, recommendation, required in (
                ("IPERF_UDP_PACKET_LOSS_HIGH", "loss_pct", policy.udp_loss_warning_pct, "UDP_DELIVERY", "송수신 호스트와 경로 상태를 함께 점검하고 충분한 시간으로 반복하세요.", ["lost_packets"]),
                ("IPERF_UDP_JITTER_HIGH", "jitter_ms", policy.udp_jitter_warning_ms, "UDP_DELAY_VARIATION", "같은 datagram 크기와 목표 전송률로 지연 변동을 재측정하세요.", []),
            ):
                result = rule(code, "%" if key == "loss_pct" else "ms", observed[key],
                    {"operator": ">", "value": limit}, [key, "duration_seconds", "total_packets"] + required,
                    group, recommendation)
                if code.endswith("JITTER_HIGH") and not configured["datagram_bytes"] and execution == "ok":
                    result.state = "UNKNOWN_CONFIGURATION"
                    result.missing_fields.append("datagram_bytes")
                    result.reason = "datagram 설정을 확인할 수 없어 지터 평가를 보류합니다."
                rules.append(result)
            if rules[0].state == "DEGRADED" and rules[1].state == "DEGRADED":
                rules[0].state = "SUPPRESSED_DUPLICATE"
                rules[0].reason = "동일 UDP 시험의 손실 경고에 수신 처리량 미달을 보조 근거로 그룹화했습니다."
        quality = ("unavailable" if execution in ("error", "timeout", "skipped") else
                   "partial" if any(r.state in ("INSUFFICIENT_DATA", "UNKNOWN_CONFIGURATION") for r in rules) else
                   ("short_test" if (observed["duration_seconds"] or 0) < policy.min_duration_seconds else "low_sample")
                   if any(r.state == "LOW_SAMPLE" for r in rules) else "complete")
        protocols[protocol] = ProtocolPerformance(execution_status=execution, quality=quality,
            observed=observed, configured=configured, derived=derived, rules=rules)
    all_rules = protocols["tcp"].rules + protocols["udp"].rules
    states = {r.state for r in all_rules}
    if "DEGRADED" in states:
        status = "DEGRADED"
    elif all(p.execution_status == "skipped" for p in protocols.values()):
        status = "SKIPPED"
    elif "TEST_ERROR" in states:
        status = "PARTIAL" if any(p.execution_status == "ok" for p in protocols.values()) else "TEST_ERROR"
    elif states - {"NO_VIOLATION", "POLICY_DISABLED", "SUPPRESSED_DUPLICATE"}:
        status = "INSUFFICIENT_DATA"
    else:
        status = "NO_VIOLATION"
    findings = [f"{r.code}: {r.value} {r.unit}; {r.reason}" for r in all_rules if r.state == "DEGRADED"]
    return PerformanceOut(measurement_id=measurement_id, policy_version=policy.policy_version, policy_hash=digest,
        policy_snapshot=snapshot, status=status, quality="complete" if all(p.quality == "complete" for p in protocols.values()) else "partial",
        tcp=protocols["tcp"], udp=protocols["udp"], findings=findings,
        limitations=["LAB/Preview 기준이며 운영 장애 경보나 Health Score에 반영하지 않습니다.",
                     "제한된 송신 목표의 끝단 간 시험으로 최대 링크 대역폭이나 장애 장비를 확정하지 않습니다.",
                     "기존 측정은 현재 정책으로 읽기 전용 평가하며 당시 저장 진단이 아닙니다."])

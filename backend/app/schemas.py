from datetime import datetime
from math import isclose
from typing import Annotated, Any, Literal

from pydantic import BaseModel, ConfigDict, Field, StrictBool, model_validator
from .performance import PerformanceOut
from .link_layer import LinkLayerMetrics
from .ai_evidence import AIExplanationOut


NonnegativeNumber = Annotated[float, Field(strict=True, ge=0, allow_inf_nan=False)]
PositiveNumber = Annotated[float, Field(strict=True, gt=0, allow_inf_nan=False)]
NonnegativeCount = Annotated[int, Field(strict=True, ge=0)]
PositiveCount = Annotated[int, Field(strict=True, gt=0)]
ProtocolStatus = Literal["ok", "error", "timeout", "skipped", "unknown"]


class InterfaceInfo(BaseModel):
    name: str
    mac: str | None = None
    ipv4: list[str] = Field(default_factory=list)
    link_speed_mbps: int | None = None


class AgentRegister(BaseModel):
    agent_id: str = Field(min_length=1, max_length=128)
    hostname: str
    os: str
    agent_version: str
    interfaces: list[InterfaceInfo] = Field(default_factory=list)
    capabilities: list[str] = Field(default_factory=list)


class TargetProfile(BaseModel):
    internet_host: str | None = None
    dns_domain: str | None = None
    http_url: str | None = None
    iperf_host: str | None = None
    iperf_port: Annotated[int, Field(strict=True, ge=1, le=65535)] | None = None


class PingMetrics(BaseModel):
    min_rtt_ms: float | None = None
    avg_rtt_ms: float | None = None
    max_rtt_ms: float | None = None
    packet_loss_pct: float | None = None
    jitter_ms: float | None = None


class DNSQuerySuccess(BaseModel):
    model_config = ConfigDict(extra="forbid")

    system: StrictBool | None = None
    google: StrictBool | None = None
    cloudflare: StrictBool | None = None


class DNSResolverResult(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    status: Literal["ok", "timeout", "connection_refused", "dns_error", "no_answer", "error", "skipped"]
    rcode: Annotated[str, Field(min_length=1, max_length=64)] | None = None
    transport: Literal["udp", "tcp", "unknown"] | None = None

    @model_validator(mode="after")
    def validate_response(self):
        if self.status in ("timeout", "connection_refused", "skipped") and self.rcode is not None:
            raise ValueError("no DNS response code exists for timeout/connection_refused/skipped")
        if self.status == "ok" and self.rcode is not None and self.rcode.upper() != "NOERROR":
            raise ValueError("ok requires NOERROR or an unobserved (null) rcode")
        return self


class DNSResolverResults(BaseModel):
    model_config = ConfigDict(extra="forbid")

    system: DNSResolverResult | None = None
    google: DNSResolverResult | None = None
    cloudflare: DNSResolverResult | None = None


class DNSMetrics(BaseModel):
    system_ms: float | None = None
    cloudflare_ms: float | None = None
    google_ms: float | None = None
    resolved_ip: str | None = None
    query_success: DNSQuerySuccess | None = None
    resolver_results: DNSResolverResults | None = None

    @model_validator(mode="after")
    def validate_resolvers(self):
        for name in ("system", "google", "cloudflare"):
            success = getattr(self.query_success, name, None)
            result = getattr(self.resolver_results, name, None)
            if (success is False or (result is not None and result.status != "ok")) and getattr(self, f"{name}_ms") is not None:
                raise ValueError(f"{name}_ms must be null for a failed/skipped query; real successful 0 ms is allowed")
            if result is not None and success is not None and success != (result.status == "ok"):
                raise ValueError(f"{name} query_success disagrees with resolver status")
        return self


class TracerouteMetrics(BaseModel):
    hop_count: int | None = None
    latency_jump_hop: int | None = None
    latency_jump_ms: float | None = None
    hops: list[Any] = Field(default_factory=list)


class HTTPMetrics(BaseModel):
    dns_ms: float | None = None
    connect_ms: float | None = None
    tls_ms: float | None = None
    ttfb_ms: float | None = None
    total_ms: float | None = None
    status_code: int | None = None


class ControlledTCPProbe(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, allow_inf_nan=False)

    status: Literal["ok", "partial", "error", "skipped"]
    target: Annotated[str, Field(min_length=1, max_length=2048)] | None = None
    duration_seconds: PositiveNumber | None = None
    requested_connections: NonnegativeCount | None = None
    successful_connections: NonnegativeCount | None = None
    captured_packets: NonnegativeCount | None = None
    retransmissions: NonnegativeCount | None = None
    retransmission_pct: Annotated[float, Field(strict=True, ge=0, le=100, allow_inf_nan=False)] | None = None
    duplicate_ack: NonnegativeCount | None = None
    rst: NonnegativeCount | None = None
    zero_window: NonnegativeCount | None = None

    @model_validator(mode="after")
    def validate_capture(self):
        if self.requested_connections is not None and self.successful_connections is not None and self.successful_connections > self.requested_connections:
            raise ValueError("successful_connections must not exceed requested_connections")
        if self.captured_packets is not None:
            for field in ("retransmissions", "duplicate_ack", "rst", "zero_window"):
                count = getattr(self, field)
                if count is not None and count > self.captured_packets:
                    raise ValueError(f"{field} must not exceed captured_packets")
            if self.captured_packets == 0 and self.retransmission_pct is not None:
                raise ValueError("retransmission_pct must be null for an empty capture")
            if self.captured_packets and self.retransmissions is not None and self.retransmission_pct is not None and not isclose(
                self.retransmission_pct, 100 * self.retransmissions / self.captured_packets, rel_tol=0, abs_tol=0.010000000001
            ):
                raise ValueError("retransmission_pct disagrees with retransmissions/captured_packets by more than 0.01 percentage point")
        if self.status == "skipped" and any(getattr(self, field) is not None for field in (
            "duration_seconds", "successful_connections", "captured_packets", "retransmissions", "retransmission_pct", "duplicate_ack", "rst", "zero_window"
        )):
            raise ValueError("skipped probe observations must be null")
        return self


class TCPMetrics(BaseModel):
    captured_packets: int | None = None
    retransmissions: int | None = None
    retransmission_pct: float | None = None
    duplicate_ack: int | None = None
    rst: int | None = None
    zero_window: int | None = None
    controlled_probe: ControlledTCPProbe | None = None


class ThroughputMetrics(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, allow_inf_nan=False)

    tcp_mbps: NonnegativeNumber | None = None
    udp_mbps: NonnegativeNumber | None = None
    udp_jitter_ms: NonnegativeNumber | None = None
    udp_loss_pct: Annotated[float, Field(strict=True, ge=0, le=100, allow_inf_nan=False)] | None = None
    tcp_target_mbps: PositiveNumber | None = None
    tcp_sender_mbps: NonnegativeNumber | None = None
    tcp_receiver_mbps: NonnegativeNumber | None = None
    tcp_retransmits: NonnegativeCount | None = None
    tcp_requested_duration_seconds: PositiveNumber | None = None
    tcp_duration_seconds: PositiveNumber | None = None
    tcp_streams: PositiveCount | None = None
    tcp_test_status: ProtocolStatus | None = None
    udp_target_mbps: PositiveNumber | None = None
    udp_sender_mbps: NonnegativeNumber | None = None
    udp_receiver_mbps: NonnegativeNumber | None = None
    udp_lost_packets: NonnegativeCount | None = None
    udp_total_packets: NonnegativeCount | None = None
    udp_receiver_packets: NonnegativeCount | None = None
    udp_requested_duration_seconds: PositiveNumber | None = None
    udp_duration_seconds: PositiveNumber | None = None
    udp_streams: PositiveCount | None = None
    udp_datagram_bytes: PositiveCount | None = None
    udp_test_status: ProtocolStatus | None = None
    iperf_contract_version: Literal["iperf-summary-v1"] | None = None
    test_direction: Literal["agent_to_target"] | None = None
    test_status: Literal["ok", "partial", "error", "skipped", "unknown"] | None = None
    iperf_version: Annotated[str, Field(min_length=1, max_length=128)] | None = None

    @model_validator(mode="after")
    def validate_summary(self):
        for protocol in ("tcp", "udp"):
            alias = getattr(self, f"{protocol}_mbps")
            receiver = getattr(self, f"{protocol}_receiver_mbps")
            if alias is not None and receiver is not None and alias != receiver:
                raise ValueError(f"{protocol}_mbps must equal {protocol}_receiver_mbps")
            if alias is None and receiver is not None:
                setattr(self, f"{protocol}_mbps", receiver)
            execution = getattr(self, f"{protocol}_test_status")
            observed = ("mbps", "sender_mbps", "receiver_mbps", "duration_seconds") + (
                ("retransmits",) if protocol == "tcp" else ("jitter_ms", "loss_pct", "lost_packets", "total_packets", "receiver_packets")
            )
            if execution in ("error", "timeout", "skipped") and any(
                getattr(self, f"{protocol}_{field}") is not None for field in observed
            ):
                raise ValueError(f"{protocol} failed/skipped measurements must be null")
            if execution == "ok" and getattr(self, f"{protocol}_mbps") is None:
                raise ValueError(f"{protocol} ok requires measured receiver throughput")
        lost, total = self.udp_lost_packets, self.udp_total_packets
        if lost is not None and total is not None and lost > total:
            raise ValueError("udp_lost_packets must not exceed udp_total_packets")
        if self.udp_receiver_packets is not None and total is not None and self.udp_receiver_packets > total:
            raise ValueError("udp_receiver_packets must not exceed the loss denominator udp_total_packets")
        if (total == 0 or self.udp_receiver_packets == 0) and (self.udp_loss_pct is not None or self.udp_jitter_ms is not None):
            raise ValueError("UDP loss/jitter require a nonzero sample; use null for no packets")
        if total and lost is not None and self.udp_loss_pct is not None and not isclose(
            self.udp_loss_pct, 100 * lost / total, rel_tol=0, abs_tol=0.010000000001
        ):
            raise ValueError("udp_loss_pct disagrees with lost/total by more than 0.01 percentage point")
        statuses = (self.tcp_test_status, self.udp_test_status)
        if self.iperf_contract_version and any(value is None for value in statuses):
            raise ValueError("iperf-summary-v1 requires both protocol execution statuses")
        if any(value is not None for value in statuses):
            if statuses == ("ok", "ok"):
                aggregate = "ok"
            elif "ok" in statuses:
                aggregate = "partial"
            elif statuses == ("skipped", "skipped"):
                aggregate = "skipped"
            elif any(value in ("error", "timeout") for value in statuses):
                aggregate = "error"
            else:
                aggregate = "unknown"
            if self.test_status is not None and self.test_status != aggregate:
                raise ValueError("test_status disagrees with protocol execution statuses")
            self.test_status = aggregate
        elif self.test_status not in (None, "unknown"):
            raise ValueError("test_status requires protocol execution statuses")
        return self


class Metrics(BaseModel):
    link_layer: LinkLayerMetrics | None = None
    gateway_ping: PingMetrics | None = None
    internet_ping: PingMetrics | None = None
    dns: DNSMetrics | None = None
    traceroute: TracerouteMetrics | None = None
    http: HTTPMetrics | None = None
    tcp: TCPMetrics | None = None
    throughput: ThroughputMetrics | None = None


class NetworkInfo(BaseModel):
    default_interface: str | None = None
    local_ip: str | None = None
    gateway: str | None = None
    dns_servers: list[str] = Field(default_factory=list)


class CollectorStatus(BaseModel):
    name: str
    status: str
    message: str = ""


class MeasurementIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    schema_version: str = Field(pattern=r"^1\.0$")
    agent_id: str = Field(min_length=1, max_length=128)
    timestamp: datetime
    target_profile: TargetProfile
    network: NetworkInfo
    metrics: Metrics
    collector_status: list[CollectorStatus] = Field(default_factory=list)

    @model_validator(mode="after")
    def validate_iperf_collector(self):
        throughput = self.metrics.throughput
        if throughput and throughput.test_status is not None:
            allowed = {"unknown", "unavailable"} if throughput.test_status == "unknown" else {throughput.test_status}
            if any(item.name == "iperf3" and item.status not in allowed for item in self.collector_status):
                raise ValueError("iperf3 collector status disagrees with throughput.test_status")
        return self


class RuleDiagnosisOut(BaseModel):
    severity: str
    findings: list[str]
    triggered_rules: list[str]


class AIDiagnosisOut(BaseModel):
    available: bool
    severity: str | None = None
    primary_cause: str | None = None
    confidence: str | None = None
    measured_facts: list[str] = Field(default_factory=list)
    rule_findings: list[str] = Field(default_factory=list)
    hypotheses: list[str] = Field(default_factory=list)
    impact: str | None = None
    recommendations: list[str] = Field(default_factory=list)
    additional_checks: list[str] = Field(default_factory=list)
    model: str | None = None
    error: str | None = None
    explanation: AIExplanationOut | None = None


class AgentOut(BaseModel):
    agent_id: str
    hostname: str
    os: str
    agent_version: str
    last_seen: datetime
    created_at: datetime
    metadata: dict


class ScoreDeduction(BaseModel):
    code: str
    metric: str
    value: float
    unit: str
    threshold: float
    operator: Literal["gt", "ge"]
    points: float = Field(ge=0, le=100)
    assessed_points: float = Field(ge=0, le=100)
    reason: str
    group: str
    cause_group: str = "UNSPECIFIED"
    range_start: float | None = None
    range_end: float | None = None
    calculation: Literal["step", "linear"] = "step"


class CategoryScore(BaseModel):
    score: float | None = Field(default=None, ge=0, le=100)
    severity: Literal["normal", "warning", "critical", "unknown"]
    available: bool
    coverage: float = Field(ge=0, le=1)
    quality: Literal["complete", "partial", "low_sample", "unavailable"]
    low_sample: bool = False
    sample_size: int | None = Field(default=None, ge=0)
    evidence: dict[str, float] = Field(default_factory=dict)
    missing_metrics: list[str] = Field(default_factory=list)
    notes: list[str] = Field(default_factory=list)
    deductions: list[ScoreDeduction] = Field(default_factory=list)


class OverallScore(BaseModel):
    score: float | None = Field(default=None, ge=0, le=100)
    severity: Literal["normal", "warning", "critical", "unknown"]
    base_severity: Literal["normal", "warning", "critical", "unknown"] | None = None
    status: Literal["normal", "warning", "critical", "unknown"] | None = None
    guard_triggered: list[str] = Field(default_factory=list)
    guard_reason: str | None = None
    available: bool
    coverage: float = Field(ge=0, le=1)
    included_weight: float = Field(ge=0, le=1)
    quality: Literal["complete", "partial", "low_confidence", "unavailable"]
    notes: list[str] = Field(default_factory=list)


class ScoreCause(ScoreDeduction):
    category: str
    weighted_points: float = Field(ge=0, le=100)


class HealthScoreOut(BaseModel):
    measurement_id: int | None = None
    score_version: str
    config_hash: str
    weights: dict[str, float]
    overall: OverallScore
    categories: dict[str, CategoryScore]
    top_causes: list[ScoreCause] = Field(default_factory=list)
    created_at: datetime | None = None


class MeasurementOut(BaseModel):
    id: int
    agent_id: str
    timestamp: datetime
    target_profile: dict
    network: dict
    metrics: dict
    collector_status: list
    created_at: datetime
    health_score: HealthScoreOut | None = None
    performance_evaluation: PerformanceOut | None = None


class DiagnosisOut(BaseModel):
    measurement: MeasurementOut
    rule_diagnosis: RuleDiagnosisOut
    ai_diagnosis: AIDiagnosisOut

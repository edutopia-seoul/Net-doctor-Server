"""OSI mapping of observations, not a fault-localization or scoring engine."""
from typing import Any, Literal

from pydantic import BaseModel, Field

from .config import settings
from .performance import PerformanceOut, evaluate_performance, number
from .scoring import load_score_config


POLICY_VERSION = "network-layer-v1"
RULE_LAYERS = {
    "GATEWAY_UNREACHABLE": 3, "INTERNET_UNREACHABLE": 3,
    "LOCAL_PACKET_LOSS": 3, "EXTERNAL_PACKET_LOSS": 3,
    "LOCAL_HIGH_LATENCY": 3, "EXTERNAL_HIGH_LATENCY": 3,
    "TCP_RETRANSMISSION_HIGH": 4,
    "DNS_DELAY": 7, "HTTP_SERVER_RESPONSE_DELAY": 7,
}
CRITICAL_RULES = {"GATEWAY_UNREACHABLE", "INTERNET_UNREACHABLE"}
Status = Literal["NO_VIOLATION", "WARNING", "CRITICAL", "INSUFFICIENT_DATA", "NOT_ASSESSED"]
Quality = Literal["complete", "partial", "low_sample", "unavailable", "not_assessed"]


class LayerEvidence(BaseModel):
    path: str
    value: Any
    unit: str = ""
    scope: str


class LayerAssessment(BaseModel):
    layer_number: int = Field(ge=1, le=7)
    layer_name: str
    tcp_ip_layer: str
    assessment_status: Status = "INSUFFICIENT_DATA"
    data_quality: Quality = "unavailable"
    assessment_basis: list[str] = Field(default_factory=list)
    observed_evidence: list[LayerEvidence] = Field(default_factory=list)
    related_rule_codes: list[str] = Field(default_factory=list)
    limitations: list[str] = Field(default_factory=list)
    recommended_checks: list[str] = Field(default_factory=list)


class LayerCorrelation(BaseModel):
    code: str
    title: str
    layers: list[int]
    evidence_paths: list[str]
    related_rule_codes: list[str]
    interpretation: str
    scope: Literal["OBSERVATION", "LAB"] = "OBSERVATION"
    fault_location: Literal["UNDETERMINED"] = "UNDETERMINED"


class NetworkLayerOut(BaseModel):
    measurement_id: int | None = None
    policy_version: Literal["network-layer-v1"] = POLICY_VERSION
    computed_on_read: bool = True
    rule_source: Literal["stored", "unavailable"]
    quality_policy: dict
    layers: list[LayerAssessment]
    correlations: list[LayerCorrelation]
    lab_evaluation: PerformanceOut
    limitations: list[str]


def analyze_network_layers(measurement: dict, rule_diagnosis: dict | None = None,
                           measurement_id: int | None = None) -> NetworkLayerOut:
    metrics, network = measurement.get("metrics") or {}, measurement.get("network") or {}
    policy = load_score_config(settings.health_score_path)
    codes = set((rule_diagnosis or {}).get("triggered_rules") or [])
    lab = evaluate_performance(measurement, measurement_id)
    layers = [LayerAssessment(layer_number=n, layer_name=name, tcp_ip_layer=tcp_ip) for n, name, tcp_ip in (
        (1, "물리 / Physical", "Network Access"), (2, "데이터 링크 / Data Link", "Network Access"),
        (3, "네트워크 / Network", "Internet"), (4, "전송 / Transport", "Transport"),
        (5, "세션 / Session", "Application"), (6, "표현 / Presentation", "Application"),
        (7, "응용 / Application", "Application"),
    )]
    l1, l2, l3, l4, l5, l6, l7 = layers

    def evidence(layer, path, value, scope, unit=""):
        if value is not None:
            layer.observed_evidence.append(LayerEvidence(path=path, value=value, unit=unit, scope=scope))

    def section(layer, key, scope):
        for field, value in (metrics.get(key) or {}).items():
            if field == "controlled_probe":
                continue
            unit = "ms" if field.endswith("_ms") else "%" if field.endswith("_pct") else ""
            evidence(layer, f"metrics.{key}.{field}", value, scope, unit)

    def collector_quality(layer, names):
        incomplete = False
        for item in measurement.get("collector_status") or []:
            if item.get("name") in names:
                evidence(layer, f"collector_status.{item['name']}", item.get("status"), "collection")
                if item.get("status") != "ok":
                    incomplete = True
                    layer.limitations.append(f"{item['name']} Collector 상태 {item.get('status')}: 수집 실패/부분 수집을 성능 장애로 치환하지 않습니다.")
        return incomplete

    def collection_failed(names):
        return any(item.get("name") in names and item.get("status") in ("error", "timeout", "skipped", "unavailable")
                   for item in measurement.get("collector_status") or [])

    def assess(layer, evaluable, incomplete=False, observed_failure=False):
        layer.related_rule_codes = sorted(code for code in codes if RULE_LAYERS.get(code) == layer.layer_number)
        if CRITICAL_RULES.intersection(layer.related_rule_codes):
            layer.assessment_status = "CRITICAL"
        elif layer.related_rule_codes or observed_failure:
            layer.assessment_status = "WARNING"
        elif evaluable:
            layer.assessment_status = "NO_VIOLATION"
        layer.data_quality = "partial" if incomplete else "complete" if evaluable else "unavailable"
        if layer.related_rule_codes:
            layer.assessment_basis.append("저장된 기존 Rule 결과를 해당 관측 계층에 연결했습니다. 새로운 임계값으로 재판정하지 않습니다.")
        if layer.assessment_status == "NO_VIOLATION":
            layer.assessment_basis.append("평가된 지표 범위에서 기존 기준 위반이 관측되지 않았습니다. 계층 전체의 정상 확증이 아닙니다.")

    evidence(l1, "network.default_interface", network.get("default_interface"), "context_only")
    l1.limitations = ["Interface 이름은 물리 링크 상태가 아닙니다. Measurement에 Carrier/상태/속도/Duplex가 없습니다.",
                      "Agent 등록의 link_speed_mbps는 등록 시점 정보이므로 과거 Measurement의 링크 상태로 사용하지 않습니다."]
    l1.recommended_checks = ["동일 측정 시점의 Carrier, operstate, Link Speed, Duplex를 수집하세요."]
    l2.limitations = ["동일 측정 구간의 Interface error/drop 카운터 및 증가량이 없습니다."]
    l2.recommended_checks = ["rx/tx errors와 dropped의 전후 카운터·시간 구간·Interface를 함께 확인하세요."]
    for layer in (l5, l6):
        layer.assessment_status, layer.data_quality = "NOT_ASSESSED", "not_assessed"
        layer.limitations = ["독립적인 계층 측정 및 평가 정책이 없어 미평가입니다."]
    l6.limitations.append("HTTP TLS 시간만으로 전체 표현 계층 또는 암호화의 정상 여부를 판정하지 않습니다.")

    for field in ("local_ip", "gateway", "default_interface", "dns_servers"):
        evidence(l3, f"network.{field}", network.get(field), "network_context")
    for key in ("gateway_ping", "internet_ping", "traceroute"):
        section(l3, key, "icmp_path")
    ping_ready = all(number((metrics.get(key) or {}).get("avg_rtt_ms")) is not None and
                     number((metrics.get(key) or {}).get("packet_loss_pct")) is not None
                     for key in ("gateway_ping", "internet_ping"))
    path_partial = collector_quality(l3, {"gateway_ping", "internet_ping", "ping", "traceroute"})
    hops = (metrics.get("traceroute") or {}).get("hops") or []
    if any(isinstance(hop, dict) and hop.get("timeout") for hop in hops):
        path_partial = True
    assess(l3, ping_ready and rule_diagnosis is not None and not collection_failed({"gateway_ping", "internet_ping", "ping"}), path_partial or not ping_ready)
    l3.limitations.extend(["Traceroute timeout은 중간 장비의 ICMP 응답 제한일 수 있으며 장애 또는 실제 Hop 수를 확정하지 않습니다.",
                           "ICMP 관측은 대상·경로·시점에 한정됩니다. Routing Table 전체는 수집되지 않았습니다."])
    l3.recommended_checks = ["같은 시간대의 Gateway/Internet Ping 및 실제 경로를 비교하고 Agent의 netem/Interface 설정을 확인하세요."]

    tcp = metrics.get("tcp") or {}
    section(l4, "tcp", "passive_tcp")
    probe = tcp.get("controlled_probe") or {}
    for field, value in probe.items():
        unit = "s" if field == "duration_seconds" else "%" if field == "retransmission_pct" else ""
        evidence(l4, f"metrics.tcp.controlled_probe.{field}", value, "controlled_probe", unit)
    # Failed/skipped iperf values have already been masked by the existing LAB engine.
    for protocol in ("tcp", "udp"):
        result = getattr(lab, protocol)
        for field, value in result.observed.items():
            unit = "Mbps" if field.endswith("mbps") else "ms" if field == "jitter_ms" else "%" if field == "loss_pct" else "s" if field == "duration_seconds" else ""
            source_field = f"{protocol}_{field}"
            if field == "receiver_mbps" and (metrics.get("throughput") or {}).get(source_field) is None:
                source_field = f"{protocol}_mbps"
            evidence(l4, f"metrics.throughput.{source_field}", value, f"iperf_{protocol}", unit)
        for field, value in result.configured.items():
            evidence(l4, f"lab_evaluation.{protocol}.configured.{field}", value, "test_configuration")
        evidence(l4, f"lab_evaluation.{protocol}.execution_status", result.execution_status, "collection")
    captured, retrans = number(tcp.get("captured_packets")), number(tcp.get("retransmission_pct"))
    tcp_ready = captured is not None and captured > 0 and retrans is not None
    transport_partial = collector_quality(l4, {"tshark", "tcp", "tcp_controlled_probe", "iperf3"})
    assess(l4, tcp_ready and rule_diagnosis is not None and not collection_failed({"tshark", "tcp"}), transport_partial or not tcp_ready)
    l4.assessment_basis.append("운영 계층 상태는 기존 TShark TCP Rule의 평가 범위입니다. LAB 시험의 성공/실패/미평가와는 별도입니다.")
    if tcp_ready and captured < policy.tcp_min_packets:
        l4.data_quality = "low_sample"
        l4.limitations.append(f"기존 TShark 표본 {captured:g}개는 기존 기준 {policy.tcp_min_packets}개 미만입니다. Probe 표본으로 대체하지 않습니다.")
    if probe:
        successful, requested = probe.get("successful_connections"), probe.get("requested_connections")
        l4.assessment_basis.append(f"통제 Probe 상태 {probe.get('status')}: 성공 {successful if successful is not None else '미측정'} / 요청 {requested if requested is not None else '미측정'}. 기존 표본 및 iperf3와 독립 관측입니다.")
    l4.limitations.extend(["통제 Probe의 재전송 수치에는 별도 높음 판정 정책을 만들지 않았습니다. Collector error/partial은 경로 장애 확정이 아닙니다.",
                           "TCP 캡처 재전송률은 네트워크 손실률이 아닙니다. iperf3 재전송 횟수와 합산하지 않습니다.",
                           "LAB 경고·표본 부족·시험 실패는 아래 별도 LAB 결과로 제공하며 운영 계층 상태/Score에 유입하지 않습니다."])
    l4.recommended_checks = ["수동 관측과 통제 Probe의 대상·표본·연결 결과를 분리해 비교하세요. 제한 송신률 시험은 최대 대역폭 시험이 아닙니다."]

    dns, http = metrics.get("dns") or {}, metrics.get("http") or {}
    section(l7, "dns", "dns_resolvers")
    section(l7, "http", "http_application")
    dns_failures, dns_successes = [], []
    dns_partial = False
    for name in ("system", "google", "cloudflare"):
        result = (dns.get("resolver_results") or {}).get(name) or {}
        success = (dns.get("query_success") or {}).get(name)
        state = result.get("status")
        if state in ("timeout", "connection_refused", "dns_error", "no_answer") or (state is None and success is False):
            dns_failures.append(name)
        if not collection_failed({"dns"}) and (state == "ok" or success is True or (state is None and number(dns.get(f"{name}_ms")) is not None)):
            dns_successes.append(name)
        if state in ("error", "skipped") or number(dns.get(f"{name}_ms")) is None:
            dns_partial = True
    app_partial = collector_quality(l7, {"dns", "http"}) or dns_partial
    http_status = number(http.get("status_code"))
    http_policy = policy.categories["http"].metrics["http.status_code"]
    if http_status is not None and (not float(http_status).is_integer() or not http_policy.minimum <= http_status <= http_policy.maximum):
        http_status = None
    # Reuse the existing HTTP error boundary; this adds no Score or Guard input.
    http_error_boundary = http_policy.bands[0].threshold
    http_error = http_status is not None and http_status >= http_error_boundary
    app_ready = rule_diagnosis is not None and (bool(dns_successes) or (http_status is not None and not collection_failed({"http"})))
    assess(l7, app_ready, app_partial, bool(dns_failures) or http_error)
    if dns_failures:
        l7.assessment_basis.append(f"Resolver별 질의 실패 관측: {', '.join(dns_failures)}. 성공 Resolver: {', '.join(dns_successes) or '확인되지 않음'}. DNS 전체 장애 또는 실패 위치를 단정하지 않습니다.")
    if http_error:
        l7.assessment_basis.append(f"HTTP {http_status:g}: 기존 {policy.score_version} HTTP 오류 기준 ≥{http_error_boundary:g}에 해당하는 응답이며 네트워크 장애 위치를 뜻하지 않습니다.")
    l7.limitations.extend(["연결 거부는 DNS RCODE REFUSED와 구분합니다. 결측 시간은 0ms가 아닙니다.",
                           "HTTP TTFB는 네트워크와 서버 처리의 영향을 함께 받습니다. L7 관측으로 하위 계층 원인을 배제하지 않습니다."])
    l7.recommended_checks = ["실패 Resolver의 원문/RCODE/전송 방식과 성공 Resolver를 비교하고, HTTP 대상 서버와 하위 경로를 함께 확인하세요."]

    correlations = []

    def correlate(code, title, nums, paths, related, text, scope="OBSERVATION"):
        correlations.append(LayerCorrelation(code=code, title=title, layers=nums, evidence_paths=paths,
                                             related_rule_codes=sorted(related), interpretation=text, scope=scope))

    shared_delay = {"LOCAL_HIGH_LATENCY", "EXTERNAL_HIGH_LATENCY"} <= codes
    if shared_delay:
        related = {"LOCAL_HIGH_LATENCY", "EXTERNAL_HIGH_LATENCY"} | (codes & {"HTTP_SERVER_RESPONSE_DELAY", "DNS_DELAY"})
        correlate("SHARED_LATENCY", "공통 경로의 지연 관련 관측", [3, 7] if len(related) > 2 else [3],
                  ["metrics.gateway_ping.avg_rtt_ms", "metrics.internet_ping.avg_rtt_ms"] + (["metrics.http.ttfb_ms"] if "HTTP_SERVER_RESPONSE_DELAY" in related else []) + (["metrics.dns"] if "DNS_DELAY" in related else []), related,
                  "Gateway와 Internet 지연이 함께 증가했습니다. Interface/netem·로컬 공통 경로 등의 영향 가능성이 있으나 ISP나 특정 장비의 장애를 확정하지 않습니다. 응용 지연도 관련 관측으로 묶으며 독립 장애 수로 세지 않습니다.")
    if {"EXTERNAL_PACKET_LOSS", "TCP_RETRANSMISSION_HIGH"} <= codes:
        correlate("LOSS_TRANSPORT_ASSOCIATION", "손실과 전송 재시도 관련 관측", [3, 4],
                  ["metrics.internet_ping.packet_loss_pct", "metrics.tcp.retransmission_pct"] + (["metrics.gateway_ping.packet_loss_pct"] if "LOCAL_PACKET_LOSS" in codes else []), {"EXTERNAL_PACKET_LOSS", "TCP_RETRANSMISSION_HIGH"} | (codes & {"LOCAL_PACKET_LOSS"}),
                  "ICMP 손실과 TCP 재전송 증가가 함께 관측됐습니다. 대상·캡처 구간이 달라 동일 원인이라는 인과관계는 입증되지 않았습니다.")
    elif {"LOCAL_PACKET_LOSS", "EXTERNAL_PACKET_LOSS"} <= codes:
        correlate("SHARED_PACKET_LOSS", "Gateway 및 Internet 손실의 동시 관측", [3],
                  ["metrics.gateway_ping.packet_loss_pct", "metrics.internet_ping.packet_loss_pct"], {"LOCAL_PACKET_LOSS", "EXTERNAL_PACKET_LOSS"},
                  "Gateway와 Internet 대상 모두에서 ICMP 손실 경보가 관측됐습니다. 공통 Interface/경로의 영향 가능성을 검토하되 손실 위치나 동일 원인을 확정하지 않습니다.")
    if dns_failures:
        gateway = metrics.get("gateway_ping") or {}
        gateway_clear = number(gateway.get("avg_rtt_ms")) is not None and number(gateway.get("packet_loss_pct")) is not None and rule_diagnosis is not None and not codes.intersection({"LOCAL_HIGH_LATENCY", "LOCAL_PACKET_LOSS", "GATEWAY_UNREACHABLE"})
        correlate("RESOLVER_ACCESS", "Resolver별 질의 결과 차이", [3, 7] if gateway_clear else [7],
                  [f"metrics.dns.resolver_results.{name}" if (dns.get("resolver_results") or {}).get(name) else f"metrics.dns.query_success.{name}" for name in dns_failures], [],
                  ("Gateway Ping에는 기존 경보가 없습니다. " if gateway_clear else "") + "일부 Resolver의 질의 실패는 Resolver별 대상·경로·정책 문제 가능성을 나타냅니다. DNS 전체 장애나 특정 방화벽/ISP를 단정하지 않습니다.")
    if {"DNS_DELAY", "HTTP_SERVER_RESPONSE_DELAY"} <= codes and not shared_delay:
        correlate("APPLICATION_IMPACT", "DNS 및 HTTP 지연의 동시 관측", [7], ["metrics.dns", "metrics.http.ttfb_ms"], {"DNS_DELAY", "HTTP_SERVER_RESPONSE_DELAY"},
                  "DNS와 HTTP 응답 지연이 함께 관측됐습니다. 응용 영향이며 하위 경로나 대상 서버 영향을 배제할 수 없습니다.")
    degraded = [rule for protocol in (lab.tcp, lab.udp) for rule in protocol.rules if rule.state == "DEGRADED"]
    if degraded:
        correlate("LAB_PERFORMANCE", "LAB 끝단 간 성능 저하 관측", [4], ["metrics.throughput"], {rule.code for rule in degraded},
                  "기존 iperf-lab-v1의 평가 가능한 시험에서 기준 위반이 관측됐습니다. UDP 손실/수신률의 중복 경고는 기존 그룹화를 재사용하며 운영 계층 경보/Score와 분리합니다.", "LAB")
    for layer in layers:
        layer.observed_evidence.sort(key=lambda item: item.path)
    return NetworkLayerOut(measurement_id=measurement_id, rule_source="stored" if rule_diagnosis is not None else "unavailable",
                           quality_policy={"source": policy.score_version, "tcp_min_packets": policy.tcp_min_packets,
                                           "http_error_status_min": http_error_boundary},
                           layers=layers, correlations=correlations, lab_evaluation=lab,
                           limitations=["계층은 관측 지표의 관련 범위이며 실제 장애 위치가 아닙니다. 모든 관련성의 위치는 미확정입니다.",
                                        "저장된 Rule 결과와 현재 LAB 정책을 구분합니다. 과거 Rule 임계값 snapshot이 없어 당시 기준을 소급 복원하지 않습니다.",
                                        "Score·Severity Guard·저장 AI를 변경하지 않는 읽기 전용 결정론적 분석입니다."])

"""L1/L2 extension, leaving network-layer-v1 and L3-L7 unchanged."""
from typing import Literal

from pydantic import ValidationError

from .link_layer import LinkCounters, LinkLayerMetrics
from .network_layers import LayerAssessment, LayerEvidence, NetworkLayerOut, analyze_network_layers


class NetworkLayerV11Out(NetworkLayerOut):
    policy_version: Literal["network-layer-v1.1"] = "network-layer-v1.1"
    link_layer: LinkLayerMetrics | None = None


def analyze_network_layers_v1_1(measurement: dict, rule_diagnosis: dict | None = None,
                               measurement_id: int | None = None) -> NetworkLayerV11Out:
    old = analyze_network_layers(measurement, rule_diagnosis, measurement_id)
    result = NetworkLayerV11Out.model_validate(old.model_dump() | {"policy_version": "network-layer-v1.1"})
    l1, l2 = result.layers[:2]
    raw = (measurement.get("metrics") or {}).get("link_layer")
    if raw is None:
        for layer in (l1, l2):
            layer.limitations.append("이 Measurement에는 link-layer-v1 실측값이 없습니다. 등록 정보나 과거 값을 보충하지 않습니다.")
        return result
    try:
        link = LinkLayerMetrics.model_validate(raw)
    except ValidationError:
        for layer in (l1, l2):
            layer.data_quality = "partial"
            layer.limitations.append("저장된 link_layer 계약을 검증할 수 없어 평가를 보류합니다.")
        return result
    result.link_layer = link
    l1 = result.layers[0] = LayerAssessment(layer_number=1, layer_name=l1.layer_name, tcp_ip_layer=l1.tcp_ip_layer)
    l2 = result.layers[1] = LayerAssessment(layer_number=2, layer_name=l2.layer_name, tcp_ip_layer=l2.tcp_ip_layer)
    data = link.model_dump(mode="json")
    for layer in (l1, l2):
        for field in ("interface", "status", "sample_started_at", "sample_finished_at", "duration_seconds"):
            layer.observed_evidence.append(LayerEvidence(path=f"metrics.link_layer.{field}", value=data[field], scope="link_sample", unit="s" if field == "duration_seconds" else ""))
    for field in ("carrier", "operstate", "speed_mbps", "duplex"):
        l1.observed_evidence.append(LayerEvidence(path=f"metrics.link_layer.{field}", value=data[field], scope="physical_link", unit="Mbps" if field == "speed_mbps" else ""))
    for field in ("counters_before", "counters_after", "counters_delta", "counter_interval_valid", "counter_invalid_reason"):
        l2.observed_evidence.append(LayerEvidence(path=f"metrics.link_layer.{field}", value=data[field], scope="link_counters"))
    active_interface = (measurement.get("network") or {}).get("default_interface")
    same_interface = link.interface is not None and (active_interface is None or link.interface == active_interface)
    usable = same_interface and link.status in ("ok", "partial")
    if not same_interface:
        for layer in (l1, l2):
            layer.limitations.append("Interface가 미확인 또는 Measurement의 기본 Interface와 달라 현재 경로의 L1/L2 평가를 보류합니다.")
    if link.status in ("error", "skipped"):
        for layer in (l1, l2):
            layer.limitations.append("수집 실패/미실행은 실제 링크 down이나 오류 0건을 뜻하지 않습니다.")
    if usable:
        if link.carrier is False or link.operstate in ("down", "lowerlayerdown", "notpresent"):
            l1.assessment_status = "WARNING"
            l1.assessment_basis.append("Carrier 부재 또는 Interface down 상태가 실제 관측됐습니다. 케이블/포트/설정 중 어느 것이 원인인지는 미확정입니다.")
        elif link.carrier is True and link.operstate == "up":
            l1.assessment_status = "NO_VIOLATION"
            l1.assessment_basis.append("측정 시점 Carrier와 operstate에서 down 징후가 관측되지 않았습니다. 링크 전체 성능의 정상 확증이 아닙니다.")
        physical_complete = all(value is not None for value in (link.carrier, link.operstate, link.speed_mbps, link.duplex)) and link.operstate in ("up", "down", "lowerlayerdown", "notpresent") and link.duplex != "unknown"
        l1.data_quality = "complete" if physical_complete and link.status == "ok" else "partial"
        if link.counter_interval_valid is True and link.counters_delta is not None:
            delta = link.counters_delta
            changes = [(field, getattr(delta, field)) for field in ("rx_errors", "tx_errors", "rx_dropped", "tx_dropped")]
            increased = [(field, value) for field, value in changes if value is not None and value > 0]
            complete = all(getattr(delta, field) is not None for field in LinkCounters.model_fields)
            l2.data_quality = "complete" if complete and link.status == "ok" else "partial"
            if increased:
                l2.assessment_status = "WARNING"
                l2.assessment_basis.append("측정 구간 Counter 증가 관측: " + ", ".join(f"{field} +{value}" for field, value in increased) + ". 추가 점검이 필요하며 물리적 손상이나 장애 위치를 확정하지 않습니다.")
            elif complete:
                l2.assessment_status = "NO_VIOLATION"
                l2.assessment_basis.append("유효 구간의 RX/TX errors/drops 증가가 관측되지 않았습니다. 누적 Counter의 과거 오류를 현재 장애로 해석하지 않습니다.")
                if delta.rx_packets == delta.tx_packets == 0:
                    l2.limitations.append("해당 구간의 RX/TX 패킷 증가가 0이므로 실제 부하에서의 성능은 검증되지 않았습니다.")
        else:
            l2.data_quality = "partial"
            l2.limitations.append("Counter 구간이 유효하지 않거나 증가량이 결측이어서 누적값으로 현재 오류를 판정하지 않습니다.")
    l1.limitations.extend(["100Mbps 또는 half duplex라는 값만으로 성능 장애를 판정하지 않습니다.", "Full duplex만으로 링크 전체가 정상이라고 단정하지 않습니다."])
    l1.recommended_checks = ["관측 시각의 Interface/Carrier/협상 상태와 호스트 설정·포트 상태를 함께 확인하세요."]
    l2.limitations.append("오류/drop 증가는 netdev Counter 관측이며 케이블 손상, 패킷 손실률 또는 특정 계층의 원인을 확정하지 않습니다.")
    l2.recommended_checks = ["같은 Interface의 유효 구간, 카운터 초기화 여부, 드라이버/큐/호스트 처리 상황을 확인하세요."]
    for layer in (l1, l2):
        layer.observed_evidence.sort(key=lambda item: item.path)
    return result

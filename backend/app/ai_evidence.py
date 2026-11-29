"""Versioned, server-owned evidence. Collectors and diagnosis policies stay unchanged."""
from typing import Any, Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field


class Evidence(BaseModel):
    evidence_id: str
    kind: str
    value: Any


class GroundedText(BaseModel):
    model_config = ConfigDict(extra="forbid")
    text: Annotated[str, Field(min_length=8, max_length=160)]
    evidence_ids: list[str] = Field(min_length=1, max_length=4)


class NarrativeV2(BaseModel):
    model_config = ConfigDict(extra="forbid")
    summary: GroundedText
    possible_causes: list[GroundedText] = Field(max_length=1)
    impact: GroundedText
    recommended_checks: list[GroundedText] = Field(min_length=1, max_length=3)


class NarrativeDraft(BaseModel):
    """Flat model output; the server assembles the public explanation and impact."""
    model_config = ConfigDict(extra="forbid")
    summary: str = Field(min_length=8, max_length=160)
    summary_evidence_ids: list[str] = Field(min_length=1, max_length=4)
    possible_cause: str | None
    possible_cause_evidence_ids: list[str] = Field(max_length=4)
    recommended_check: str = Field(min_length=8, max_length=160)
    check_evidence_ids: list[str] = Field(min_length=1, max_length=4)


class AIExplanationOut(BaseModel):
    policy_version: Literal["ai-diagnosis-v2"] = "ai-diagnosis-v2"
    prompt_version: Literal["ai-evidence-v2"] = "ai-evidence-v2"
    source: Literal["ollama", "deterministic_fallback"]
    summary: GroundedText
    observed_findings: list[Evidence]
    affected_layers: list[dict]
    possible_causes: list[GroundedText]
    impact: GroundedText
    recommended_checks: list[GroundedText]
    limitations: list[str]
    confidence: Literal["LOW", "MEDIUM"]
    generation: dict


def build_evidence(measurement: dict, rules: dict, history: list[dict]) -> dict:
    from .network_layers_v1_1 import analyze_network_layers_v1_1
    from .performance import evaluate_performance

    raw = measurement.get("evidence_measurement", measurement)
    metrics = raw.get("metrics") or {}
    evidence = []

    def add(path, kind, value):
        evidence.append(Evidence(evidence_id=path, kind=kind, value=value).model_dump())

    add("measurement_scope", "limitation", {
        "scope": measurement.get("analysis_scope", "agent_measurement"),
        "fault_location": "UNDETERMINED",
    })
    for section in ("link_layer", "gateway_ping", "internet_ping", "dns", "traceroute", "http", "tcp"):
        value = metrics.get(section)
        if section == "tcp" and isinstance(value, dict):
            value = {k: v for k, v in value.items() if k != "controlled_probe"}
        add(f"metrics.{section}", "measurement", value)
    add("metrics.tcp.controlled_probe", "measurement", (metrics.get("tcp") or {}).get("controlled_probe"))
    add("rule_engine", "deterministic", rules)
    score = measurement.get("health_score")
    add("health_score", "deterministic", score)
    performance = evaluate_performance(raw).model_dump(mode="json")
    for protocol in ("tcp", "udp"):
        result = performance[protocol]
        add(f"performance.{protocol}", "lab_evaluation", {
            "mode": "LAB", "policy_version": performance["policy_version"],
            **{k: result[k] for k in ("execution_status", "quality", "configured", "observed", "derived")},
            "rules": [{k: r[k] for k in ("code", "state", "value", "unit", "threshold", "cause_group")}
                      for r in result["rules"]],
        })
    layers = analyze_network_layers_v1_1(raw, rules).model_dump(mode="json")
    layer_states = []
    for layer in layers["layers"]:
        state = {k: layer[k] for k in ("layer_number", "layer_name", "assessment_status", "data_quality", "related_rule_codes")}
        layer_states.append(state)
        add(f"network_layers.L{layer['layer_number']}", "deterministic", state)
    add("collector_status", "limitation", raw.get("collector_status", []))
    if history:
        add("recent_history", "history", history[:4])
    limitations = [
        "평가된 관측 범위와 실제 장애 발생 위치는 다릅니다. 특정 장비나 ISP 원인은 확정되지 않았습니다.",
        "L5/L6는 독립 측정이 없어 미평가이며 정상 판정이 아닙니다.",
        "Health Score는 내부 종합 지표이며 만점도 전체 네트워크 정상이나 측정 완전성을 증명하지 않습니다.",
        "기존 TShark, 통제 TCP Probe, 성능 시험의 표본과 재전송 통계는 서로 다른 측정입니다.",
    ]
    for item in raw.get("collector_status", []):
        if item.get("status") not in ("ok", None):
            limitations.append(f"Collector {item.get('name')}: {item.get('status')} — 실패/미측정을 실제 손실이나 영으로 바꾸지 않습니다.")
    if score:
        limitations.extend((score.get("overall") or {}).get("notes", []))
        for name, item in (score.get("categories") or {}).items():
            if item.get("quality") not in (None, "complete") or item.get("coverage", 1) < 1:
                limitations.append(f"Health {name}: quality={item.get('quality')}, coverage={item.get('coverage')}, sample_size={item.get('sample_size')}")
    if (metrics.get("throughput") or {}).get("tcp_test_status") is not None or (metrics.get("throughput") or {}).get("udp_test_status") is not None:
        limitations.append("iperf는 제한된 목표 전송률 시험입니다. 최대 대역폭 측정이 아니며 LAB 기준은 운영 장애 확정 기준과 별도입니다.")
        limitations.append(f"LAB 평가 상태={performance['status']}, quality={performance['quality']}; 실패·미평가는 정상이나 성능 저하 판정이 아닙니다.")
    if measurement.get("analysis_scope") == "isolated_namespace":
        limitations.append("격리 Namespace/veth 실험입니다. 실제 물리망에서 같은 장애가 발생했다는 근거가 아닙니다.")
    quality = (score or {}).get("overall", {}).get("quality")
    return {"policy_version": "ai-diagnosis-v2", "evidence": evidence,
            "affected_layers": layer_states, "limitations": list(dict.fromkeys(limitations)),
            "confidence": "MEDIUM" if quality == "complete" else "LOW"}

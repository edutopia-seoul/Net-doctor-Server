import json
import re
from typing import Annotated, Literal

import httpx
from pydantic import BaseModel, ConfigDict, Field

from .config import settings
from .performance import OBSERVED, evaluate_performance


class StructuredAI(BaseModel):
    model_config = ConfigDict(extra="ignore")
    severity: Literal["normal", "warning", "critical"] = "warning"
    primary_cause: str = "근거가 부족합니다."
    confidence: Literal["LOW", "MEDIUM", "HIGH"] = "LOW"
    measured_facts: list[str] = Field(default_factory=list)
    rule_findings: list[str] = Field(default_factory=list)
    hypotheses: list[str] = Field(default_factory=list)
    impact: str = "제공된 측정값만으로 영향 범위를 판단할 수 없습니다."
    recommendations: list[str] = Field(default_factory=list)
    additional_checks: list[str] = Field(default_factory=list)
    explanation: dict | None = None


class PerformanceAnalysisOut(BaseModel):
    measurement_id: int
    available: bool
    stored: Literal[False] = False
    policy_version: str
    model: str
    analysis: StructuredAI | None = None
    error: str | None = None


class PerformanceNarrative(BaseModel):
    severity: Literal["normal", "warning", "critical"] = "warning"
    confidence: Literal["LOW", "MEDIUM", "HIGH"] = "LOW"
    hypotheses: list[Annotated[str, Field(max_length=32)]] = Field(default_factory=list, max_length=1)
    impact: str = Field(default="", max_length=32)
    recommendations: list[Annotated[str, Field(max_length=32)]] = Field(default_factory=list, max_length=1)
    additional_checks: list[Annotated[str, Field(max_length=32)]] = Field(default_factory=list, max_length=1)


RULE_ISSUES = {
    "INTERNET_UNREACHABLE": "인터넷 연결 불가", "GATEWAY_UNREACHABLE": "게이트웨이 연결 불가",
    "LOCAL_PACKET_LOSS": "게이트웨이 구간 패킷 손실", "EXTERNAL_PACKET_LOSS": "외부 구간 패킷 손실",
    "LOCAL_HIGH_LATENCY": "게이트웨이 지연", "EXTERNAL_HIGH_LATENCY": "인터넷 지연",
    "DNS_DELAY": "DNS 응답 지연", "TCP_RETRANSMISSION_HIGH": "TCP 재전송 증가",
    "HTTP_SERVER_RESPONSE_DELAY": "HTTP 서버 응답 지연", "INSUFFICIENT_DATA": "측정 데이터 부족",
}


def _rule_primary_cause(rules: dict) -> str:
    codes = rules.get("triggered_rules") or []
    return ("관측된 문제: " + ", ".join(RULE_ISSUES.get(code, code) for code in codes)
            if codes else "규칙 기준에서 뚜렷한 장애 징후가 확인되지 않았습니다.")


SYSTEM_PROMPT = """You are NetDoctor AI.
Use only supplied network measurements and rule-engine findings.
The supplied health_score is a read-only server calculation with deduction evidence.
You may explain its causes qualitatively. Never calculate, revise, invent, or return
health scores, category scores, health status, data quality, guard decisions,
weights, or deductions. They are not AI estimates.
The weighted score and final health status are different: a guard can keep
status warning despite a high average score. Explain only the supplied guard
reason; cause groups describe potentially related effects, not proven causes.
Never invent measurements.
Clearly separate measured facts, rule-engine findings, and hypotheses.
If evidence is insufficient, state that additional measurement is required.
Do not claim certainty when multiple causes are possible.
Traceroute timeouts alone do not prove a path failure; routers may ignore probes.
If packet loss is zero and HTTP succeeds, do not claim the network is unreachable.
If no rule fired and available metrics are normal, describe a normal state.
An unresolved DNS collector or a zero timing is not evidence of DNS delay.
A resolved_ip is the queried site's address, not a configured DNS server.
Do not call DNS slow unless DNS_DELAY fired. Impact may describe possible user
effects of fired rules or collector errors, not introduce new metric faults.
Put unproven causes only in hypotheses. The server derives primary_cause from
rule findings, so do not generate primary_cause.
Do not put numbers or IP addresses in generated narrative text; exact values
already appear in server-supplied measured_facts and rule_findings.
Return only JSON with keys: severity, confidence, hypotheses, impact,
recommendations, additional_checks. The server adds primary_cause,
measured_facts, and rule_findings from trusted data; do not repeat them.
severity must be normal, warning, or critical. confidence must be LOW, MEDIUM, or HIGH.
Keep every array to at most 1 short item and each string to one short sentence.
Always return a non-null string for impact, including normal results.
Write all human-facing string values in Korean. Keep JSON keys, severity and
confidence enum values, metric names, rule codes, IP addresses, units, and
measured numbers unchanged. Never translate or alter measured values.
"""

PERFORMANCE_PROMPT = """
The performance_context separates configured parameters, observed receiver/sender
measurements, server-derived ratios, and LAB rule evaluations. Targets are not
measurements. A paced test is not a measurement of maximum network capacity.
Do not infer packet loss from throughput, or treat a failed/skipped UDP test as
packet loss. TCP retransmits is a sender count, never a TShark percentage.
LOW_SAMPLE and UNKNOWN_CONFIGURATION require additional measurements; do not
claim normal network performance or a confirmed fault from an unqualified test.
Do not assert a specific router, Wi-Fi AP or ISP caused the observations.
Hypotheses must remain tentative and only appear in hypotheses. LAB evaluations
are separate from legacy health scores and production rules. POLICY_DISABLED is
not evidence of absence of retransmissions. Never invent any missing values.
"""


def performance_context(measurement: dict) -> dict:
    evaluation = measurement.get("performance_evaluation") or evaluate_performance(measurement).model_dump(mode="json")
    return {
        "policy_version": evaluation["policy_version"], "mode": "LAB", "status": evaluation["status"],
        "protocols": {p: {"configured_parameters": evaluation[p]["configured"],
                           "observed_metrics": evaluation[p]["observed"],
                           "derived_values": evaluation[p]["derived"],
                           "execution_status": evaluation[p]["execution_status"],
                           "quality": evaluation[p]["quality"],
                           "rule_evaluations": [{key: rule[key] for key in ("code", "state", "value", "unit", "threshold", "missing_fields")}
                                                for rule in evaluation[p]["rules"]]}
                      for p in ("tcp", "udp")},
    }


def _json_from_text(text: str) -> dict:
    return json.loads(re.sub(r"^```(?:json)?\s*|\s*```$", "", text.strip(), flags=re.I))


def _short_text(value) -> str:
    if isinstance(value, str):
        return value
    return json.dumps(value, ensure_ascii=False, separators=(",", ":"))


def _text_list(value) -> list[str]:
    items = value if isinstance(value, list) else [value]
    texts = [_short_text(item).strip() for item in items if item is not None]
    return [item for item in texts if item.lower() not in ("", "null", "none")
            and re.search(r"[A-Za-z가-힣]", item) and not re.search(r"\d", item)]


def _measured_facts(measurement: dict) -> list[str]:
    facts = []
    for section, values in measurement.get("metrics", {}).items():
        if isinstance(values, dict):
            if section == "throughput":
                values = values.copy()
                for protocol in ("tcp", "udp"):
                    allowed = {f"{protocol}_{name}" for name in OBSERVED[protocol]}
                    if values.get(f"{protocol}_test_status") in ("error", "timeout", "skipped"):
                        allowed = set()
                    alias, canonical = f"{protocol}_mbps", f"{protocol}_receiver_mbps"
                    if values.get(canonical) is None and values.get(f"{protocol}_test_status") not in ("error", "timeout", "skipped"):
                        allowed.add(alias)
                    for key in list(values):
                        if key.startswith(protocol + "_") and key not in allowed:
                            del values[key]
                values = {key: value for key, value in values.items() if key.startswith(("tcp_", "udp_"))}
            for key, value in values.items():
                if isinstance(value, (int, float, str)) and not isinstance(value, bool):
                    facts.append(f"{section}.{key}={value}")
    return facts


def analyze(measurement: dict, rules: dict, history: list[dict]) -> tuple[StructuredAI | None, str | None]:
    try:
        model_measurement = measurement.copy()
        model_measurement["metrics"] = measurement.get("metrics", {}).copy()
        context = None
        if model_measurement["metrics"].get("throughput"):
            context = performance_context(measurement)
            model_measurement["metrics"].pop("throughput", None)
            model_measurement.pop("performance_evaluation", None)
            model_measurement["performance_context"] = context
        traceroute = model_measurement["metrics"].get("traceroute")
        if isinstance(traceroute, dict):
            model_measurement["metrics"]["traceroute"] = {key: value for key, value in traceroute.items() if key != "hops"}
        response = httpx.post(
            f"{settings.ollama_base_url.rstrip('/')}/api/chat",
            json={"model": settings.ollama_model, "stream": False, "think": False,
                  "format": PerformanceNarrative.model_json_schema() if context else "json",
                  "options": {"num_predict": 320, "temperature": 0}, "messages": [
                {"role": "system", "content": SYSTEM_PROMPT + (PERFORMANCE_PROMPT if context else "")},
                {"role": "user", "content": json.dumps({"measurement": model_measurement, "rule_engine": rules, "recent_history": history}, ensure_ascii=False)},
            ]}, timeout=120,
        )
        response.raise_for_status()
        raw = _json_from_text(response.json().get("message", {}).get("content", ""))
        if context:
            raw = PerformanceNarrative.model_validate(raw).model_dump()
        for key in ("measured_facts", "rule_findings", "hypotheses", "recommendations", "additional_checks"):
            raw[key] = _text_list(raw.get(key, []))
        raw["measured_facts"] = _measured_facts(measurement)
        raw["rule_findings"] = rules["findings"]
        raw["primary_cause"] = _rule_primary_cause(rules)
        raw["impact"] = _short_text(raw["impact"]).strip() if raw.get("impact") is not None else ""
        if context:
            for field in ("hypotheses", "recommendations", "additional_checks"):
                raw[field] = [text for text in raw[field] if not re.search(r"최대.*(?:대역폭|속도)|확정|확실|단정", text)]
            raw["hypotheses"] = [text for text in raw["hypotheses"] if re.search(r"가능|추정|수 있|가설|필요|불명", text)]
            if re.search(r"\d|최대.*(?:대역폭|속도)|확정|확실|단정", raw["impact"]):
                raw["impact"] = ""
        if not raw["impact"]:
            raw["impact"] = ("현재 측정값에서는 사용자 영향이 확인되지 않았습니다." if rules.get("severity", raw.get("severity")) == "normal"
                             else "영향 범위를 판단하려면 추가 확인이 필요합니다.")
        if not raw["recommendations"]:
            raw["recommendations"] = (["현재 상태를 유지하며 주기적으로 다시 측정하세요."] if rules.get("severity", raw.get("severity")) == "normal"
                                      else ["관련 지표를 재측정하고 장비 상태를 확인하세요."])
        return StructuredAI.model_validate(raw), None
    except Exception as exc:
        return None, f"{type(exc).__name__}: {exc}"


def analyze_performance(measurement: dict) -> tuple[StructuredAI | None, str | None]:
    """Explicit non-persisting explanation. Primary cause and evidence stay deterministic."""
    evaluation = evaluate_performance(measurement)
    rules = {"severity": "warning" if evaluation.status == "DEGRADED" else "normal",
             "triggered_rules": [], "findings": evaluation.findings}
    performance_measurement = {"metrics": {"throughput": measurement.get("metrics", {}).get("throughput")},
                               "target_profile": measurement.get("target_profile", {}),
                               "performance_evaluation": evaluation.model_dump(mode="json")}
    result, error = analyze(performance_measurement, rules, [])
    if result:
        result.severity = rules["severity"]
        summaries = {
            "NO_VIOLATION": "현재 시험에서 LAB 기준 위반이 관측되지 않았습니다. 재전송 높음 기준은 미확정입니다.",
            "PARTIAL": "일부 프로토콜의 시험이 실패했습니다. 성공한 시험의 실측값은 별도로 제공합니다.",
            "TEST_ERROR": "시험이 실패하여 성능 저하나 손실률을 판정할 수 없습니다.",
            "SKIPPED": "시험이 실행되지 않아 성능을 평가하지 않았습니다.",
        }
        result.primary_cause = ("LAB 성능 저하 관측: " + ", ".join(r.code for p in (evaluation.tcp, evaluation.udp) for r in p.rules if r.state == "DEGRADED")
                                if evaluation.status == "DEGRADED" else
                                summaries.get(evaluation.status,
                                    "시험 수집은 성공했지만 시간·표본 또는 설정 부족으로 성능 평가가 보류되었습니다."
                                    if evaluation.tcp.execution_status == evaluation.udp.execution_status == "ok" else
                                    "시험 설정 또는 실측 자료가 부족하여 성능 평가가 보류되었습니다."))
        result.rule_findings = [f"{r.code}: {r.state} — {r.reason}" for p in (evaluation.tcp, evaluation.udp) for r in p.rules]
        if evaluation.quality != "complete":
            result.confidence = "LOW"
            result.impact = "현재 자료만으로 정상 성능이나 장애 영향을 확정할 수 없습니다."
            result.additional_checks = ["동일 조건에서 충분한 시간과 패킷 수를 확보하여 반복 측정하세요."]
            result.recommendations = ["현재 관측값을 보존하고 시험 시간과 표본 수를 늘려 재확인하세요."]
    return result, error

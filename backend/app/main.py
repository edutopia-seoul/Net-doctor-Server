from datetime import datetime, timezone
from math import isfinite
from secrets import compare_digest
from typing import Literal

from fastapi import Depends, FastAPI, Header, HTTPException, Query, status
from fastapi.encoders import jsonable_encoder
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from sqlalchemy import desc, select
from sqlalchemy.orm import Session

from .ai import _measured_facts, PerformanceAnalysisOut
from .ai_v2 import AIAnalysisOut, analyze_v2 as analyze
from .config import settings
from .db import Base, engine, get_db
from .models import AIDiagnosis, AIExplanation, Agent, Measurement, RuleDiagnosis
from .rule_engine import diagnose
from .performance import PerformanceOut, evaluate_performance, load_performance_policy
from .network_layers import NetworkLayerOut, analyze_network_layers
from .network_layers_v1_1 import NetworkLayerV11Out, analyze_network_layers_v1_1
from .schemas import AgentOut, AgentRegister, AIDiagnosisOut, DiagnosisOut, HealthScoreOut, MeasurementIn, MeasurementOut, RuleDiagnosisOut, ThroughputMetrics
from .score_store import store_score, stored_score, validate_stored_policy
from .scoring import load_score_config


app = FastAPI(title="NetDoctor Server", version="0.2.1")


@app.exception_handler(RequestValidationError)
async def validation_error_handler(request, exc):
    # Invalid nonfinite input must produce JSON-safe 422, not a serialization error.
    detail = jsonable_encoder(exc.errors(), custom_encoder={float: lambda value: value if isfinite(value) else str(value)})
    return JSONResponse(status_code=422, content={"detail": detail})


@app.on_event("startup")
def startup():
    load_performance_policy()
    config = load_score_config(settings.health_score_path)
    Base.metadata.create_all(bind=engine)
    with Session(engine) as db:
        validate_stored_policy(db, config)


def auth(x_netdoctor_key: str | None = Header(default=None)):
    if not x_netdoctor_key or not compare_digest(x_netdoctor_key, settings.agent_api_key):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="invalid API key")


def legacy_diagnostic_metrics(metrics: dict) -> dict:
    # Quality metadata is stored/displayed only; keep Rule and AI inputs unchanged.
    result = metrics.copy()
    result.pop("link_layer", None)
    for category, fields in (("dns", ("query_success", "resolver_results")), ("tcp", ("controlled_probe",))):
        if isinstance(result.get(category), dict):
            result[category] = {key: value for key, value in result[category].items() if key not in fields}
    return result


def measurement_out(row: Measurement, score_version: str | None = None) -> MeasurementOut:
    metrics = row.metrics.copy()
    if isinstance(metrics.get("throughput"), dict):
        metrics["throughput"] = {**dict.fromkeys(ThroughputMetrics.model_fields), **metrics["throughput"]}
    return MeasurementOut(id=row.id, agent_id=row.agent_id, timestamp=row.timestamp, target_profile={"iperf_port": None, **row.target_profile},
                          network=row.network, metrics=metrics, collector_status=row.collector_status, created_at=row.created_at,
                          health_score=stored_score(row, score_version or load_score_config(settings.health_score_path).score_version),
                          performance_evaluation=evaluate_performance({"metrics": row.metrics, "target_profile": row.target_profile}, row.id))


def diagnosis_out(measurement: Measurement, score_version: str | None = None) -> DiagnosisOut:
    rule, ai = measurement.rule_diagnosis, measurement.ai_diagnosis
    return DiagnosisOut(
        measurement=measurement_out(measurement, score_version),
        rule_diagnosis=RuleDiagnosisOut(severity=rule.severity, findings=rule.findings, triggered_rules=rule.triggered_rules),
        ai_diagnosis=AIDiagnosisOut(available=ai.available, severity=ai.severity, primary_cause=ai.primary_cause,
                                    confidence=ai.confidence, measured_facts=ai.measured_facts, rule_findings=ai.rule_findings,
                                    hypotheses=ai.hypotheses, impact=ai.impact, recommendations=ai.recommendations,
                                    additional_checks=ai.additional_checks, model=ai.model, error=ai.error,
                                    explanation=measurement.ai_explanation.result if measurement.ai_explanation else None),
    )


@app.get("/health")
def health():
    return {"status": "ok", "service": "netdoctor-server", "server_time": datetime.now(timezone.utc).isoformat()}


@app.post("/api/v1/agents/register", dependencies=[Depends(auth)])
def register_agent(payload: AgentRegister, db: Session = Depends(get_db)):
    row = db.scalar(select(Agent).where(Agent.agent_id == payload.agent_id))
    now = datetime.now(timezone.utc)
    metadata = {"interfaces": [i.model_dump() for i in payload.interfaces], "capabilities": payload.capabilities}
    if row:
        row.hostname, row.os, row.agent_version, row.last_seen, row.metadata_json = payload.hostname, payload.os, payload.agent_version, now, metadata
    else:
        row = Agent(agent_id=payload.agent_id, hostname=payload.hostname, os=payload.os, agent_version=payload.agent_version,
                    last_seen=now, metadata_json=metadata)
        db.add(row)
    db.commit()
    return {"status": "ok", "agent_id": row.agent_id, "server_time": now.isoformat()}


@app.get("/api/v1/agents", response_model=list[AgentOut], dependencies=[Depends(auth)])
def list_agents(db: Session = Depends(get_db)):
    rows = db.scalars(select(Agent).order_by(desc(Agent.last_seen))).all()
    return [AgentOut(agent_id=r.agent_id, hostname=r.hostname, os=r.os, agent_version=r.agent_version, last_seen=r.last_seen,
                     created_at=r.created_at, metadata=r.metadata_json) for r in rows]


@app.get("/api/v1/agents/{agent_id}", response_model=AgentOut, dependencies=[Depends(auth)])
def get_agent(agent_id: str, db: Session = Depends(get_db)):
    row = db.scalar(select(Agent).where(Agent.agent_id == agent_id))
    if not row:
        raise HTTPException(404, "agent not found")
    return AgentOut(agent_id=row.agent_id, hostname=row.hostname, os=row.os, agent_version=row.agent_version,
                    last_seen=row.last_seen, created_at=row.created_at, metadata=row.metadata_json)


@app.post("/api/v1/measurements", response_model=MeasurementOut, dependencies=[Depends(auth)])
def create_measurement(payload: MeasurementIn, db: Session = Depends(get_db)):
    agent = db.scalar(select(Agent).where(Agent.agent_id == payload.agent_id))
    if not agent:
        raise HTTPException(404, "agent must be registered first")
    agent.last_seen = datetime.now(timezone.utc)
    raw = payload.model_dump(mode="json")
    row = Measurement(agent_id=payload.agent_id, timestamp=payload.timestamp, target_profile=raw["target_profile"],
                      network=raw["network"], metrics=raw["metrics"], collector_status=raw["collector_status"])
    db.add(row)
    db.flush()
    rule = diagnose(legacy_diagnostic_metrics(raw["metrics"]), settings.rules_path)
    db.add(RuleDiagnosis(measurement_id=row.id, **rule))
    score = store_score(db, row, load_score_config(settings.health_score_path), rule_diagnosis=rule)
    db.commit()
    db.refresh(row)
    history_rows = db.scalars(select(Measurement).where(Measurement.agent_id == payload.agent_id).order_by(desc(Measurement.timestamp)).limit(5)).all()
    history = [{"timestamp": h.timestamp.isoformat(), "metrics": {"gateway_ping": h.metrics.get("gateway_ping"),
                                                                    "internet_ping": h.metrics.get("internet_ping"),
                                                                    "dns": legacy_diagnostic_metrics(h.metrics).get("dns")}} for h in history_rows if h.id != row.id][:4]
    # Only future AI calls receive the separate LAB context; legacy Score/Rule stay unchanged.
    ai_raw = raw | {"metrics": legacy_diagnostic_metrics(raw["metrics"]),
                    "performance_evaluation": evaluate_performance(raw, row.id).model_dump(mode="json")}
    try:
        result, error = analyze(ai_raw | {"health_score": score.model_dump(mode="json"), "evidence_measurement": raw}, rule, history)
    except Exception as exc:
        # Measurement, Rule and Score were committed before any AI work.
        result, error = None, type(exc).__name__
    if result:
        db.add(AIDiagnosis(measurement_id=row.id, available=error is None, error=error, severity=result.severity, primary_cause=result.primary_cause,
                           confidence=result.confidence, measured_facts=result.measured_facts, rule_findings=result.rule_findings,
                           hypotheses=result.hypotheses, impact=result.impact, recommendations=result.recommendations,
                           additional_checks=result.additional_checks, model=settings.ollama_model))
        if result.explanation:
            db.add(AIExplanation(measurement_id=row.id, policy_version="ai-diagnosis-v2", result=result.explanation))
    else:
        db.add(AIDiagnosis(measurement_id=row.id, available=False, error=error, model=settings.ollama_model,
                           severity=rule["severity"], measured_facts=_measured_facts(ai_raw), rule_findings=rule["findings"],
                           recommendations=["AI analysis unavailable - rule-based diagnosis is still available."]))
    db.commit()
    return measurement_out(row)


@app.get("/api/v1/measurements", response_model=list[MeasurementOut], dependencies=[Depends(auth)])
def list_measurements(agent_id: str | None = None, limit: int = Query(50, ge=1, le=200),
                      score_version: str | None = Query(None, max_length=64), db: Session = Depends(get_db)):
    query = select(Measurement).order_by(desc(Measurement.timestamp)).limit(limit)
    if agent_id:
        query = query.where(Measurement.agent_id == agent_id)
    return [measurement_out(r, score_version) for r in db.scalars(query).all()]


@app.get("/api/v1/measurements/{measurement_id}", response_model=MeasurementOut, dependencies=[Depends(auth)])
def get_measurement(measurement_id: int, score_version: str | None = Query(None, max_length=64), db: Session = Depends(get_db)):
    row = db.get(Measurement, measurement_id)
    if not row:
        raise HTTPException(404, "measurement not found")
    return measurement_out(row, score_version)


@app.get("/api/v1/measurements/{measurement_id}/health-score", response_model=HealthScoreOut, dependencies=[Depends(auth)])
def get_health_score(measurement_id: int, score_version: str | None = Query(None, max_length=64), db: Session = Depends(get_db)):
    row = db.get(Measurement, measurement_id)
    if not row:
        raise HTTPException(404, "measurement not found")
    result = stored_score(row, score_version or load_score_config(settings.health_score_path).score_version)
    if not result:
        raise HTTPException(404, "health score not stored for the requested version")
    return result


@app.get("/api/v1/measurements/{measurement_id}/performance", response_model=PerformanceOut, dependencies=[Depends(auth)])
def get_performance(measurement_id: int, db: Session = Depends(get_db)):
    row = db.get(Measurement, measurement_id)
    if not row:
        raise HTTPException(404, "measurement not found")
    return evaluate_performance({"metrics": row.metrics, "target_profile": row.target_profile}, row.id)


@app.post("/api/v1/measurements/{measurement_id}/performance-analysis", response_model=PerformanceAnalysisOut, dependencies=[Depends(auth)])
def explain_performance(measurement_id: int, db: Session = Depends(get_db)):
    row = db.get(Measurement, measurement_id)
    if not row:
        raise HTTPException(404, "measurement not found")
    result, error = analyze_existing(row, focus="performance")
    return {"measurement_id": row.id, "available": result is not None and error is None, "stored": False,
            "model": settings.ollama_model,
            "policy_version": load_performance_policy().policy_version,
            "analysis": result, "error": "AI analysis unavailable - rule-based diagnosis is still available." if error else None}


def analyze_existing(row: Measurement, focus: str = "network"):
    raw = {"metrics": row.metrics, "network": row.network, "target_profile": row.target_profile,
           "collector_status": row.collector_status}
    rule = row.rule_diagnosis
    rules = {"severity": rule.severity, "triggered_rules": rule.triggered_rules, "findings": rule.findings} if rule else {
        "severity": "warning", "triggered_rules": ["INSUFFICIENT_DATA"], "findings": ["저장된 규칙 결과가 없습니다."]}
    score = stored_score(row, "health-score-v1.1")
    try:
        return analyze(raw | {"health_score": score.model_dump(mode="json") if score else None, "analysis_focus": focus}, rules, [])
    except Exception as exc:
        return None, type(exc).__name__


@app.post("/api/v1/measurements/{measurement_id}/ai-analysis", response_model=AIAnalysisOut, dependencies=[Depends(auth)])
def explain_measurement(measurement_id: int, db: Session = Depends(get_db)):
    """Explicit preview: no DB insert, update, commit or legacy regeneration."""
    row = db.get(Measurement, measurement_id)
    if not row:
        raise HTTPException(404, "measurement not found")
    result, error = analyze_existing(row)
    return AIAnalysisOut(measurement_id=row.id, available=result is not None and error is None,
                         model=settings.ollama_model, analysis=result,
                         error="AI explanation unavailable; deterministic evidence remains available." if error else None)


@app.get("/api/v1/measurements/{measurement_id}/network-layers", response_model=NetworkLayerOut | NetworkLayerV11Out, dependencies=[Depends(auth)])
def get_network_layers(measurement_id: int, policy_version: Literal["network-layer-v1", "network-layer-v1.1"] = "network-layer-v1", db: Session = Depends(get_db)):
    row = db.get(Measurement, measurement_id)
    if not row:
        raise HTTPException(404, "measurement not found")
    rule = row.rule_diagnosis
    stored_rule = {"severity": rule.severity, "triggered_rules": rule.triggered_rules, "findings": rule.findings} if rule else None
    analyze_layers = analyze_network_layers_v1_1 if policy_version == "network-layer-v1.1" else analyze_network_layers
    return analyze_layers({"metrics": row.metrics, "network": row.network,
                           "target_profile": row.target_profile, "collector_status": row.collector_status}, stored_rule, row.id)


@app.get("/api/v1/diagnoses", response_model=list[DiagnosisOut], dependencies=[Depends(auth)])
def list_diagnoses(limit: int = Query(50, ge=1, le=200), score_version: str | None = Query(None, max_length=64), db: Session = Depends(get_db)):
    rows = db.scalars(select(Measurement).order_by(desc(Measurement.timestamp)).limit(limit)).all()
    return [diagnosis_out(row, score_version) for row in rows if row.rule_diagnosis and row.ai_diagnosis]


@app.get("/api/v1/diagnoses/{measurement_id}", response_model=DiagnosisOut, dependencies=[Depends(auth)])
def get_diagnosis(measurement_id: int, score_version: str | None = Query(None, max_length=64), db: Session = Depends(get_db)):
    row = db.get(Measurement, measurement_id)
    if not row or not row.rule_diagnosis or not row.ai_diagnosis:
        raise HTTPException(404, "diagnosis not found")
    return diagnosis_out(row, score_version)


@app.get("/api/v1/agents/{agent_id}/history", response_model=list[MeasurementOut], dependencies=[Depends(auth)])
def agent_history(agent_id: str, limit: int = Query(100, ge=1, le=500),
                  score_version: str | None = Query(None, max_length=64), db: Session = Depends(get_db)):
    rows = db.scalars(select(Measurement).where(Measurement.agent_id == agent_id).order_by(desc(Measurement.timestamp)).limit(limit)).all()
    return [measurement_out(r, score_version) for r in reversed(rows)]

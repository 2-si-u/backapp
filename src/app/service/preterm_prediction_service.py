"""CPP 학습 모델(앙상블, 없으면 로지스틱 회귀)로 검진별 조산(37주 미만) 확률과 이유를 계산합니다.

연구용 시제품입니다. 1959~1965년 미국 자료로 학습했고 교차검증 AUC가 0.64 안팎으로 구분력이 낮습니다.
증상일지는 학습 자료에 시점 정보가 없어 확률에 넣지 않고 규칙 기반 신호로만 함께 보여줍니다.
모델 결과가 저장되지 않은 기존 검진의 조회에만 사용합니다.
"""
import json
import math
from datetime import datetime, timedelta
from pathlib import Path

from sqlalchemy import select, func

from app.config.risk_features import LEGACY_FEATURE_SCHEMA_VERSION
from app.model.fetus_model import Fetus
from app.model.pregnancy_baseline_model import PregnancyBaseline
from app.model.pregnancy_record_model import PregnancyRecord
from app.model.pregnancy_symptom_model import PregnancySymptom
from app.service.doctor_patient_service import KST
from app.service.preterm_triage_service import evaluate, SYMPTOM_DAYS
from app.service.preterm_ensemble import load_ensemble

MODEL = json.loads((Path(__file__).parents[1] / "config" / "preterm_model.json").read_text(encoding="utf-8"))
OUTPUT_DEFINITION = "37주 미만 출산 확률 (CPP 1959~1965 단태아 학습, AUC {:.2f})"


def predict(values):
    """values: 입력 키 -> 숫자 또는 None. (확률, 항목별 log-odds 기여, 결측 키) 반환."""
    total = MODEL["intercept"]
    items, missing = [], []
    for key, spec in MODEL["features"].items():
        value = values.get(key)
        if value is None:
            missing.append(key)  # 학습 평균으로 대체 = 기여 0
            continue
        effect = spec["coef"] * (value - spec["mean"]) / spec["scale"]
        total += effect
        items.append({"key": key, "value": effect, "direction": "increase" if effect > 0 else "decrease"})
    return 1 / (1 + math.exp(-total)), items, missing


def score(values):
    """앙상블 모델이 있으면 사용하고, 파일이나 xgboost가 없으면 기존 로지스틱 회귀로 계산합니다."""
    ensemble = load_ensemble()
    if ensemble:
        probability, items, missing = ensemble.predict(values)
        return probability, items, missing, ensemble.version, ensemble.preterm_rate, ensemble.cv_auc
    probability, items, missing = predict(values)
    return (probability, items, missing, MODEL["model_version"],
            MODEL["metrics"]["preterm_rate"], MODEL["metrics"]["cv_auc"])


async def load_diary(db, pregnancy_id, first_day, last_day):
    start = datetime.combine(first_day, datetime.min.time(), tzinfo=KST)
    end = datetime.combine(last_day + timedelta(days=1), datetime.min.time(), tzinfo=KST)
    rows = (await db.execute(
        select(PregnancyRecord.id, PregnancyRecord.preg_record_date, PregnancySymptom.preg_symptoms_type)
        .outerjoin(PregnancySymptom, PregnancySymptom.pregnancy_record_id == PregnancyRecord.id)
        .where(PregnancyRecord.pregnancy_id == pregnancy_id,
            PregnancyRecord.preg_record_date >= start, PregnancyRecord.preg_record_date < end))).all()
    diary = {}
    for record_id, recorded_at, symptom in rows:
        entry = diary.setdefault(record_id, (recorded_at.astimezone(KST).date(), set()))
        if symptom:
            entry[1].add(symptom)
    return list(diary.values())


def needs_legacy_prediction(record):
    return record["feature_schema_version"] == LEGACY_FEATURE_SCHEMA_VERSION and any(
        run["risk_kind"] == "PRETERM" and run["status"] == "NOT_CONFIGURED"
        for run in record["predictions"]
    )


async def attach_predictions(db, pregnancy, records):
    """기존 검진에서 저장 결과가 없는 경우에만 조회용 예측을 제공합니다."""
    legacy_records = [record for record in records if needs_legacy_prediction(record)]
    if not legacy_records:
        return records
    baseline = await db.get(PregnancyBaseline, pregnancy.id)
    prior_births = baseline.previous_births if baseline else None
    prior_preterm = baseline.previous_preterm_births if baseline else None
    fetus_count = await db.scalar(select(func.count()).select_from(Fetus).where(Fetus.pregnancy_id == pregnancy.id))
    today = datetime.now(KST).date()
    lmp = pregnancy.pregnancy_gestational_reference.astimezone(KST).date()
    latest_id = max(records, key=lambda r: (r["visited_at"], r["id"]))["id"]
    for record in legacy_records:
        visit = datetime.fromisoformat(record["visited_at"]).date()
        values = dict(record["feature_values"] or {})
        if values.get("gestational_age_at_visit_weeks") is None:
            values["gestational_age_at_visit_weeks"] = (visit - lmp).days / 7
        if values.get("parity") is None:
            values["parity"] = prior_births
        weeks = values["gestational_age_at_visit_weeks"]

        # 가장 최근 검진은 오늘까지의 일지를 반영합니다.
        last_day = today if record["id"] == latest_id else visit
        diary = await load_diary(db, pregnancy.id, last_day - timedelta(days=SYMPTOM_DAYS - 1), last_day)
        systolic, diastolic = values.get("systolic_bp_mmhg"), values.get("diastolic_bp_mmhg")
        signals = evaluate(gest_weeks=weeks, prior_preterm=prior_preterm,
            fetus_count=fetus_count, diary=diary,
            blood_pressure=None if systolic is None and diastolic is None else (visit, systolic, diastolic))

        values["prior_preterm"] = None if prior_preterm is None else float(prior_preterm)
        probability, items, missing, version, average, auc = score(values)
        notes = [reason["text"] for reason in signals["reasons"]]
        if not diary:
            notes.append(f"{last_day:%m.%d}까지 {SYMPTOM_DAYS}일간 증상일지 없음")
        reason = None
        if fetus_count >= 2:
            reason = "다태임신은 모델 학습 대상이 아니어서 확률을 계산하지 않습니다."
        elif not 4 <= weeks < 37:
            reason = "임신 4~36주 검진만 확률을 계산합니다."
        elif {"systolic_bp_mmhg", "diastolic_bp_mmhg", "maternal_weight_kg"} <= set(missing):
            reason = "혈압과 체중이 모두 없어 확률을 계산하지 않습니다."

        run = next(p for p in record["predictions"] if p["risk_kind"] == "PRETERM")
        run.update(status="NOT_APPLICABLE" if reason else "SUCCEEDED", model_version=version,
            output_kind="PROBABILITY", output_definition=OUTPUT_DEFINITION.format(auc), score_0_100=None,
            probability=None if reason else probability,
            feature_schema_version=record["feature_schema_version"], predicted_at=datetime.now(KST).isoformat(),
            explanation={"items": [] if reason else items, "notes": notes, "unavailable_reason": reason,
                "missing": missing, "average": average, "auc": auc})
    return records

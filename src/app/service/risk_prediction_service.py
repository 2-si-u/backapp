"""저장된 산모 분류 및 CPP 조산 회귀 모델의 입력 변환과 추론."""

import json
import logging
from datetime import datetime, timezone
from functools import lru_cache
from math import exp, isclose, isfinite, nan
from pathlib import Path

from app.config.risk_features import FEATURE_MAP
from app.service.doctor_patient_service import KST


WEIGHTS = Path(__file__).resolve().parents[1] / "config" / "risk_weights"
MODEL_VERSIONS = {"MATERNAL": "maternal-catboost-20261126", "PRETERM": "cpp-22-catboost-4x-20261210"}
MATERNAL_COLUMNS = (
    "age", "temperature_c", "heart_rate_bpm", "systolic_bp_mmhg",
    "diastolic_bp_mmhg", "bmi_kg_m2", "hba1c_percent", "fasting_glucose_mg_dl",
)
BASELINE_COLUMNS = {
    "이전임신_횟수": "previous_pregnancies",
    "이전생존출생_횟수": "previous_live_births",
    "이전주산기사망_횟수": "previous_perinatal_deaths",
    "이전태아사망_횟수": "previous_fetal_deaths",
    "이전사산_횟수": "previous_stillbirths",
    "이전신생아사망_횟수": "previous_neonatal_deaths",
    "직전임신종료_주수": "last_pregnancy_end_weeks",
    "등록시_흡연기간_년_원본값": "smoking_years_at_registration",
}
HISTORY_COLUMNS = {
    "체중_lb": ("maternal_weight_kg", 1 / 0.45359237),
    "수축기혈압_mmHg": ("systolic_bp_mmhg", 1),
    "이완기혈압_mmHg": ("diastolic_bp_mmhg", 1),
}
CURRENT_PRETERM_COLUMNS = {
    "검진체중_lb_원본코드": "maternal_weight_kg",
    "수축기혈압_mmHg_원본코드": "systolic_bp_mmhg",
    "이완기혈압_mmHg_원본코드": "diastolic_bp_mmhg",
    **BASELINE_COLUMNS,
    "산모키_in": "height_cm",
    "임신전체중_lb": "prepregnancy_weight_kg",
}
PRIOR_LABS = {
    "헤모글로빈": ("hemoglobin_g_dl", 40, 200),
    "헤마토크릿": ("hematocrit_percent", 120, 600),
}
# CPP 22번이 사용한 검진 CSV의 LMP 기준 관측 범위입니다.
CPP_FIRST_DAY, CPP_LAST_DAY = 100, 258
logger = logging.getLogger(__name__)


def kst_date(value):
    return value.astimezone(KST).date() if isinstance(value, datetime) else value


def measurements_in_order(previous_records):
    # 같은 날짜의 기록은 최종 작성 건으로 대표시켜 CPP의 하루 한 방문 계약을 유지합니다.
    visits = {}
    for visited_at, features in previous_records:
        visits[kst_date(visited_at)] = features or {}
    return sorted(visits.items())


def maternal_inputs(current, baseline, age):
    height = baseline.get("height_cm")
    weight = current.get("maternal_weight_kg")
    inputs = {key: current.get(key) for key in MATERNAL_COLUMNS}
    inputs["age"] = age
    inputs["bmi_kg_m2"] = weight / (height / 100) ** 2 if height and weight else None
    return inputs


def preterm_inputs(current, baseline, pregnancy_history, pregnancy, birth, day, previous):
    reference = kst_date(pregnancy.pregnancy_gestational_reference)
    registered = kst_date(pregnancy.pregnancy_created_at)
    # 원자료 OB10처럼 현재 검진일보다 이른 검사만 사용합니다.
    labs = {}
    for label, (key, minimum, maximum) in PRIOR_LABS.items():
        for lab_day, fields in reversed(previous):
            value = fields.get(key)
            if value is None or not minimum <= value * 10 <= maximum:
                continue
            labs[f"직전_{label}_원본값"] = round(value * 10)
            labs[f"{label}_검사후경과일"] = (day - lab_day).days
            break
    # 학습에서 검진 이력은 같은 LMP 관측 범위의 방문으로 계산했습니다.
    previous = [(date, fields) for date, fields in previous if reference and
                CPP_FIRST_DAY <= (date - reference).days <= CPP_LAST_DAY]
    gestational_day = (day - reference).days if reference else None
    registered_days = (registered - reference).days if reference and registered and registered <= day else None
    # CPP의 방문 블록 기본정보(나이·출산력)는 방문마다 동일합니다.
    age = completed_years(birth, min(registered, day) if registered else day)
    weight = current.get("maternal_weight_kg")
    prepregnancy_weight = baseline.get("prepregnancy_weight_kg")
    height = baseline.get("height_cm")
    elapsed = (day - previous[-1][0]).days if previous else None
    inputs = {
        "검진일수_LMP기준": gestational_day,
        "산모나이_년_방문블록기본정보": age,
        "이전출산력_원본코드_방문블록기본정보": pregnancy_history.get("previous_births"),
        "검진체중_lb_원본코드": weight / 0.45359237 if weight else None,
        "수축기혈압_mmHg_원본코드": current.get("systolic_bp_mmhg"),
        "이완기혈압_mmHg_원본코드": current.get("diastolic_bp_mmhg"),
        "등록시_임신주수": registered_days // 7 if registered_days is not None and registered_days >= 7 else None,
        "이전조산_횟수": pregnancy_history.get("previous_preterm_births"),
        "산모키_in": height / 2.54 if height else None,
        "임신전체중_lb": prepregnancy_weight / 0.45359237 if prepregnancy_weight else None,
        "이전검진횟수": len(previous),
        "직전검진후_경과일": elapsed,
    }
    inputs.update({column: baseline.get(key) for column, key in BASELINE_COLUMNS.items()})
    inputs.update(labs)

    for column, (key, scale) in HISTORY_COLUMNS.items():
        # 기존 draft-v1 기록의 생체 측정값 0은 CPP 학습에서 쓰는 숫자 결측으로 처리합니다.
        prior_fields = previous[-1][1] if previous else {}
        prior = prior_fields.get(key) or None
        value = current.get(key)
        prior_values = [fields[key] * scale for _, fields in previous[-3:] if fields.get(key)]
        change = (value - prior) * scale if prior is not None and value is not None else None
        inputs[f"직전_{column}"] = prior * scale if prior is not None else None
        inputs[f"직전대비_{column}"] = change
        inputs[f"주당변화_{column}"] = change * 7 / elapsed if change is not None and elapsed else None
        inputs[f"이전최대3회평균_{column}"] = sum(prior_values) / len(prior_values) if prior_values else None
    return inputs


def completed_years(birth, day):
    if birth is None or birth > day:
        return None
    before_birthday = (day.month, day.day) < (birth.month, birth.day)
    return day.year - birth.year - before_birthday


@lru_cache(maxsize=1)
def cpp_settings():
    return json.loads((WEIGHTS / "preterm.json").read_text(encoding="utf-8-sig"))


def cpp_contract():
    settings = cpp_settings()
    return settings["입력 컬럼"], settings["범주형"]


@lru_cache(maxsize=2)
def load_model(kind):
    from catboost import CatBoostClassifier, CatBoostRegressor

    if kind == "MATERNAL":
        model = CatBoostClassifier().load_model(str(WEIGHTS / "maternal.cbm"))
        if tuple(model.feature_names_) != MATERNAL_COLUMNS or list(model.classes_) != [0, 1, 2]:
            raise ValueError("Unexpected maternal model contract")
    else:
        model = CatBoostRegressor().load_model(str(WEIGHTS / "preterm.cbm"))
        columns, categories = cpp_contract()
        if model.feature_names_ != columns or [columns[i] for i in model.get_cat_feature_indices()] != categories:
            raise ValueError("Unexpected CPP model contract")
    return model


def preterm_score(weeks):
    settings = cpp_settings()
    logit = (settings["조산 판정 기준 주"] - weeks) / settings["거리점수 시그모이드 폭_주"]
    odds = exp(-abs(logit))
    return 100 / (1 + odds) if logit >= 0 else 100 * odds / (1 + odds)


def maternal_score(probabilities):
    return 50 * probabilities[1] + 100 * probabilities[2]


def maternal_score_from_logits(logits):
    peak = max(logits)
    weights = [exp(float(logit - peak)) for logit in logits]
    total = sum(weights)
    return maternal_score([weight / total for weight in weights])


def evaluate(kind, inputs, missing, reason=None, current=None):
    run = {"input_snapshot": inputs, "model_version": MODEL_VERSIONS[kind]}
    if missing or reason:
        return run | {"status": "INSUFFICIENT_DATA", "result_payload": {"missing": missing, "reason": reason}}
    try:
        from catboost import Pool

        model = load_model(kind)
        current = current or {}
        if kind == "MATERNAL":
            pool = Pool([[inputs[key] for key in MATERNAL_COLUMNS]], feature_names=list(MATERNAL_COLUMNS), thread_count=1)
            probabilities = model.predict_proba(pool, thread_count=1)[0].tolist()
            if not all(isfinite(value) for value in probabilities):
                raise ValueError("Non-finite maternal model output")
            level = max(range(3), key=probabilities.__getitem__)
            score = maternal_score(probabilities)
            shap = model.get_feature_importance(data=pool, type="ShapValues", thread_count=1)[0]
            logits = shap.sum(axis=1)
            if not isclose(maternal_score_from_logits(logits), score, rel_tol=0, abs_tol=1e-7):
                raise ValueError("Maternal SHAP logits do not reproduce the risk index")
            items = [
                {"key": key, "value": current[key], "score_impact_points": score - maternal_score_from_logits(logits - impact)}
                for key, impact in zip(MATERNAL_COLUMNS, shap[:, :-1].T, strict=True)
                if FEATURE_MAP.get(key, {}).get("source") == "visit" and current.get(key) is not None
            ]
            output = {
                "output_kind": "RISK_INDEX",
                "output_definition": "산모 위험 분류 지수 (0–100점)",
                "score_0_100": score,
                "result_payload": {"risk_level": level, "class_scores": probabilities},
            }
        else:
            columns, categories = cpp_contract()
            features = [
                "미기록" if inputs[key] is None and key in categories else nan if inputs[key] is None else inputs[key]
                for key in columns
            ]
            pool = Pool([features], cat_features=categories, feature_names=columns, thread_count=1)
            weeks = float(model.predict(pool, thread_count=1)[0])
            if not isfinite(weeks):
                raise ValueError("Non-finite CPP model output")
            shap = model.get_feature_importance(data=pool, type="ShapValues", thread_count=1)[0]
            if not isclose(float(shap.sum()), weeks, rel_tol=0, abs_tol=1e-7):
                raise ValueError("CPP SHAP does not sum to predicted delivery weeks")
            score = preterm_score(weeks)
            allowed = cpp_settings()["화면 표시 가능 항목"]
            items = []
            for column, contribution in zip(columns, shap[:-1], strict=True):
                key = CURRENT_PRETERM_COLUMNS.get(column)
                value = current.get(key)
                if column in allowed and inputs[column] is not None and value is not None:
                    items.append({"key": key, "value": value,
                                  "score_impact_points": score - preterm_score(weeks - float(contribution))})
            output = {
                "output_kind": "RISK_INDEX",
                "output_definition": "37주 기준 거리 점수 (0–100점)",
                "score_0_100": score,
                "result_payload": {"predicted_delivery_weeks": weeks},
            }
        # 각 항목의 SHAP 성분을 하나씩 제외한 점수와 비교합니다. 비선형 점수의 가산 분해는 아닙니다.
        items.sort(key=lambda item: abs(item["score_impact_points"]), reverse=True)
        output["explanation_payload"] = {"score_contributions": items}
        return run | output | {"status": "SUCCEEDED", "predicted_at": datetime.now(timezone.utc)}
    except Exception:
        logger.error("Risk inference failed for model %s", MODEL_VERSIONS[kind])
        return run | {"status": "FAILED"}


def baseline_values(fields):
    return {
        key: value for key, value in (fields or {}).items()
        if FEATURE_MAP.get(key, {}).get("source") == "baseline" and value is not None
    }


def predict_visit(pregnancy, birth, visited_at, current, previous_records, baseline, pregnancy_history):
    day = kst_date(visited_at)
    birth = kst_date(birth)
    earlier_records = [(date, fields) for date, fields in previous_records if kst_date(date) < day]

    maternal = maternal_inputs(current, baseline, completed_years(birth, day))
    maternal_labels = {"age": "산모 생년월일"}
    missing = [maternal_labels.get(key) or FEATURE_MAP[key]["label"] for key, value in maternal.items()
               if value is None and key != "bmi_kg_m2"]
    if maternal["bmi_kg_m2"] is None:
        if not baseline.get("height_cm"):
            missing.append("산모 키")
        if not current.get("maternal_weight_kg"):
            missing.append("검진 당시 체중")
    maternal_run = evaluate("MATERNAL", maternal, missing, current=current)

    try:
        columns, _ = cpp_contract()
    except (OSError, ValueError, KeyError):
        logger.error("CPP model input contract could not be loaded")
        return {"MATERNAL": maternal_run, "PRETERM": {
            "status": "FAILED", "input_snapshot": {}, "model_version": MODEL_VERSIONS["PRETERM"],
        }}
    extracted = preterm_inputs(current, baseline, pregnancy_history, pregnancy, birth, day, measurements_in_order(earlier_records))
    # NESTEP에서 CPP 소변 알부민·부종 원본 코드를 수집하지 않으므로 결측으로 둡니다.
    preterm = {key: extracted.get(key) for key in columns}
    required = {
        "검진일수_LMP기준": "마지막 생리 시작일",
        "산모나이_년_방문블록기본정보": "산모 생년월일",
        "이전출산력_원본코드_방문블록기본정보": "이전 출산 횟수",
        "검진체중_lb_원본코드": "검진 당시 체중",
        "수축기혈압_mmHg_원본코드": "수축기 혈압",
        "이완기혈압_mmHg_원본코드": "이완기 혈압",
    }
    missing = [label for key, label in required.items() if preterm[key] is None]
    gestational_day = preterm["검진일수_LMP기준"]
    reason = None
    if gestational_day is not None and not CPP_FIRST_DAY <= gestational_day <= CPP_LAST_DAY:
        reason = "CPP 학습 범위인 임신 14주 2일~36주 6일의 검진만 결과를 제공합니다."
    entered = {
        key: value for key, value in current.items()
        if FEATURE_MAP.get(key, {}).get("source") != "baseline" or value == baseline.get(key)
    }
    return {"MATERNAL": maternal_run, "PRETERM": evaluate("PRETERM", preterm, missing, reason, entered)}

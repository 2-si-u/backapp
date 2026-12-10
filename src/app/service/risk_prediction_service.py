"""저장된 산모 분류(LightGBM 순서형) 및 CPP 조산 회귀 모델의 입력 변환과 추론."""

import json
import logging
import operator
from datetime import datetime, timezone
from functools import lru_cache
from math import ceil, exp, floor, isfinite, nan
from pathlib import Path

from app.config.risk_features import FEATURE_MAP
from app.service.doctor_patient_service import KST


WEIGHTS = Path(__file__).resolve().parents[1] / "config" / "risk_weights"
MODEL_VERSIONS = {"MATERNAL": "maternal-lightgbm-20261210", "PRETERM": "cpp-11-catboost-20261204"}
MATERNAL_COLUMNS = (
    "age", "temperature_c", "heart_rate_bpm", "systolic_bp_mmhg",
    "diastolic_bp_mmhg", "bmi_kg_m2", "hba1c_percent", "fasting_glucose_mg_dl",
)
MATERNAL_WEIGHT_FILES = ("maternal_ge1.txt", "maternal_ge2.txt")
# 화면에 안내할 때 쓰는 이름입니다. 나이·BMI는 입력 폼 항목이 아니라 계산값입니다.
MATERNAL_LABELS = {
    "age": "산모 나이(생년월일)", "bmi_kg_m2": "BMI(키·검진 당시 체중)",
    **{key: FEATURE_MAP[key]["label"] for key in (
        "temperature_c", "heart_rate_bpm", "systolic_bp_mmhg", "diastolic_bp_mmhg",
        "hba1c_percent", "fasting_glucose_mg_dl")},
}
RULE_OPERATORS = {">=": operator.ge, "<=": operator.le, ">": operator.gt, "<": operator.lt}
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
# CPP 11번 학습 CSV의 검진일수 관측 범위입니다.
CPP_FIRST_DAY, CPP_LAST_DAY = 100, 258
# 화면용확률보정.joblib에서 추출한 양성 클래스(37주 미만) 로지스틱 계수입니다.
CALIBRATION_COEFFICIENT = 0.6418248155385531
CALIBRATION_INTERCEPT = -1.5403277573384608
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
    # 학습에서 검진 이력도 같은 LMP 관측 범위의 방문으로 계산했습니다.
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
def cpp_contract():
    settings = json.loads((WEIGHTS / "preterm.json").read_text(encoding="utf-8-sig"))
    return settings["입력컬럼"], settings["범주형"]


@lru_cache(maxsize=1)
def maternal_contract():
    """산모 모델의 입력 컬럼·학습 범위·임상 규칙입니다. 범위는 바깥쪽으로 소수 둘째 자리에서 올림해 비교하고 표시합니다."""
    settings = json.loads((WEIGHTS / "maternal.json").read_text(encoding="utf-8-sig"))
    if tuple(settings["입력컬럼"]) != MATERNAL_COLUMNS or settings["라벨"] != ["low risk", "mid risk", "high risk"]:
        raise ValueError("Unexpected maternal model contract")
    ranges = {
        key: (floor(round(low * 100, 6)) / 100, ceil(round(high * 100, 6)) / 100)
        for key, (low, high) in settings["학습범위"].items()
    }
    return ranges, settings["임상규칙"]


@lru_cache(maxsize=2)
def load_model(kind):
    if kind == "MATERNAL":
        import lightgbm

        # 모델 파일은 줄바꿈이 바뀌면(Windows CRLF) 읽을 수 없으므로 LF로 맞춰 읽습니다.
        boosters = tuple(
            lightgbm.Booster(model_str=(WEIGHTS / name).read_bytes().replace(b"\r\n", b"\n").decode("utf-8"))
            for name in MATERNAL_WEIGHT_FILES
        )
        if any(tuple(booster.feature_name()) != MATERNAL_COLUMNS for booster in boosters):
            raise ValueError("Unexpected maternal model contract")
        return boosters
    from catboost import CatBoostRegressor

    model = CatBoostRegressor().load_model(str(WEIGHTS / "preterm.cbm"))
    columns, categories = cpp_contract()
    if model.feature_names_ != columns or [columns[i] for i in model.get_cat_feature_indices()] != categories:
        raise ValueError("Unexpected CPP model contract")
    return model


def maternal_notes(inputs):
    """입력 누락, 학습 범위 밖 값, 적용된 임상 최소 위험도 규칙을 계산합니다."""
    ranges, rules = maternal_contract()
    missing = [MATERNAL_LABELS[key] for key in MATERNAL_COLUMNS if inputs[key] is None]
    out_of_range = [
        {"key": key, "label": MATERNAL_LABELS[key], "value": round(inputs[key], 2), "min": ranges[key][0], "max": ranges[key][1]}
        for key in MATERNAL_COLUMNS
        if inputs[key] is not None and not ranges[key][0] <= inputs[key] <= ranges[key][1]
    ]
    # 규칙의 조건은 하나라도 만족하면 적용합니다. 값이 없는 항목은 규칙을 판단할 수 없습니다.
    applied = [
        {"description": rule["설명"], "min_risk_level": rule["최소위험도"]}
        for rule in rules
        if any(inputs[key] is not None and RULE_OPERATORS[symbol](inputs[key], threshold)
               for key, symbol, threshold in rule["조건"])
    ]
    return missing, out_of_range, applied


def evaluate_maternal(inputs):
    missing, out_of_range, applied = maternal_notes(inputs)
    if len(missing) == len(MATERNAL_COLUMNS):
        return {"status": "INSUFFICIENT_DATA", "result_payload": {
            "missing": missing, "reason": "입력된 측정값이 없어 계산할 수 없습니다."}}
    low_boundary, high_boundary = load_model("MATERNAL")
    row = [[nan if inputs[key] is None else float(inputs[key]) for key in MATERNAL_COLUMNS]]
    over_low = float(low_boundary.predict(row, num_threads=1)[0])
    over_high = min(float(high_boundary.predict(row, num_threads=1)[0]), over_low)
    probabilities = [1 - over_low, over_low - over_high, over_high]
    if not all(isfinite(value) for value in probabilities):
        raise ValueError("Non-finite maternal model output")
    floor_level = max((rule["min_risk_level"] for rule in applied), default=0)
    level = max(max(range(3), key=probabilities.__getitem__), floor_level)
    score = max(50 * probabilities[1] + 100 * probabilities[2], (0, 50, 100)[floor_level])
    return {
        "output_kind": "RISK_INDEX",
        "output_definition": "산모 위험 분류 지수 (0–100점)",
        "score_0_100": score,
        "result_payload": {
            "risk_level": level, "class_scores": probabilities,
            "missing": missing, "out_of_range": out_of_range, "applied_rules": applied,
        },
    }


def preterm_probability(weeks):
    logit = CALIBRATION_COEFFICIENT * (37 - weeks) + CALIBRATION_INTERCEPT
    odds = exp(-abs(logit))
    return 1 / (1 + odds) if logit >= 0 else odds / (1 + odds)


def evaluate(kind, inputs, missing, reason=None):
    run = {"input_snapshot": inputs, "model_version": MODEL_VERSIONS[kind]}
    # 산모 모델은 필수 항목이 없습니다. 값이 일부 비어도 계산하고 결과에 누락 항목을 함께 담습니다.
    if kind == "PRETERM" and (missing or reason):
        return run | {"status": "INSUFFICIENT_DATA", "result_payload": {"missing": missing, "reason": reason}}
    try:
        if kind == "MATERNAL":
            output = evaluate_maternal(inputs)
            if "status" in output:  # 측정값이 하나도 없어 계산하지 않은 경우입니다.
                return run | output
        else:
            from catboost import Pool

            model = load_model(kind)
            columns, categories = cpp_contract()
            features = [
                "미기록" if inputs[key] is None and key in categories else nan if inputs[key] is None else inputs[key]
                for key in columns
            ]
            pool = Pool([features], cat_features=categories, feature_names=columns, thread_count=1)
            weeks = float(model.predict(pool, thread_count=1)[0])
            if not isfinite(weeks):
                raise ValueError("Non-finite CPP model output")
            output = {
                "output_kind": "PROBABILITY",
                "output_definition": "CPP 내부 보정 · 37주 미만 분만",
                "probability": preterm_probability(weeks),
                "result_payload": {"predicted_delivery_weeks": weeks},
            }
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
    maternal_run = evaluate("MATERNAL", maternal, [])

    try:
        columns, _ = cpp_contract()
    except (OSError, ValueError, KeyError):
        logger.error("CPP model input contract could not be loaded")
        return {"MATERNAL": maternal_run, "PRETERM": {
            "status": "FAILED", "input_snapshot": {}, "model_version": MODEL_VERSIONS["PRETERM"],
        }}
    extracted = preterm_inputs(current, baseline, pregnancy_history, pregnancy, birth, day, measurements_in_order(earlier_records))
    # 원본 코드 매핑·검사 단위 환산이 확인되기 전까지 CPP 소변·부종·이전 혈액검사는 결측으로 둡니다.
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
    return {"MATERNAL": maternal_run, "PRETERM": evaluate("PRETERM", preterm, missing, reason)}

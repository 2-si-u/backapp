"""검진 저장 폼과 진료기록 표시에서 공유하는 입력 계약."""

FEATURE_SCHEMA_VERSION = "risk-v1"
LEGACY_FEATURE_SCHEMA_VERSION = "draft-v1"
KINDS = ("MATERNAL", "PRETERM")


def number(key, label, unit, groups, maximum, step=0.1, *, source="visit", minimum=0, note=None):
    return dict(key=key, label=label, unit=unit, groups=groups, enabled=True,
                minimum=minimum, maximum=maximum, step=step, source=source, note=note)


FEATURES = [
    number("systolic_bp_mmhg", "수축기 혈압", "mmHg", list(KINDS), 400, minimum=1),
    number("diastolic_bp_mmhg", "이완기 혈압", "mmHg", list(KINDS), 400, minimum=1),
    number("maternal_weight_kg", "검진 당시 체중", "kg", list(KINDS), 500, minimum=1),
    number("temperature_c", "체온", "°C", ["MATERNAL"], 60, minimum=1),
    number("heart_rate_bpm", "산모 심박수", "회/분", ["MATERNAL"], 400, 1, minimum=1),
    number("hba1c_percent", "당화혈색소", "%", ["MATERNAL"], 100, 0.01, minimum=0.01),
    number("fasting_glucose_mg_dl", "공복 혈당", "mg/dL", ["MATERNAL"], 2000, minimum=1,
           note="공복 상태에서 측정한 결과를 입력합니다."),
    number("hemoglobin_g_dl", "헤모글로빈", "g/dL", ["PRETERM"], 30, minimum=0.1,
           note="검진 당일 측정값을 입력해 주세요. 조산 모델은 이 값과 검사일을 다음 검진부터 사용합니다."),
    number("hematocrit_percent", "헤마토크릿", "%", ["PRETERM"], 100, minimum=0.1,
           note="검진 당일 측정값을 입력해 주세요. 조산 모델은 이 값과 검사일을 다음 검진부터 사용합니다."),
    number("height_cm", "산모 키", "cm", list(KINDS), 300, source="baseline", minimum=1),
    number("prepregnancy_weight_kg", "이번 임신 전 체중", "kg", ["PRETERM"], 500, source="baseline", minimum=1),
    number("smoking_years_at_registration", "누적 흡연 기간", "년", ["PRETERM"], 80, 1, source="baseline",
           note="이번 임신 등록 시점까지 실제로 흡연한 기간을 합산합니다. 흡연한 적이 없으면 0년을 입력합니다."),
    number("previous_pregnancies", "이전 임신 횟수", "회", ["PRETERM"], 40, 1, source="baseline",
           note="이번 임신을 제외한 총 임신 횟수입니다."),
    number("previous_live_births", "이전에 살아서 태어난 아기 수", "명", ["PRETERM"], 40, 1, source="baseline",
           note="쌍둥이가 모두 살아서 태어났다면 2명으로 기록합니다."),
    number("previous_perinatal_deaths", "이전 주산기 사망", "건", ["PRETERM"], 40, 1, source="baseline"),
    number("previous_fetal_deaths", "이전 태아 사망", "건", ["PRETERM"], 40, 1, source="baseline"),
    number("previous_stillbirths", "이전 사산", "건", ["PRETERM"], 40, 1, source="baseline"),
    number("previous_neonatal_deaths", "이전 신생아 사망", "건", ["PRETERM"], 40, 1, source="baseline"),
    number("last_pregnancy_end_weeks", "직전 임신이 끝난 주수", "주", ["PRETERM"], 50, 1,
           source="baseline", minimum=1, note="이전 임신이 있었고 종료 당시 주수를 확인할 수 있을 때 입력합니다."),
    # 기존 기록의 정정 및 조회에서만 사용하는 수동 입력 항목입니다.
    number("maternal_age_years", "산모 나이", "세", list(KINDS), 120, 1, source="legacy"),
    number("bmi_kg_m2", "체질량지수", "kg/m²", ["MATERNAL"], 150, source="legacy"),
    number("gestational_age_at_visit_weeks", "검진 당시 임신 주수", "주", ["PRETERM"], 50, source="legacy"),
    number("parity", "이전 출산 횟수", "회", ["PRETERM"], 40, 1, source="legacy"),
]

# 기존 API는 정의 보류 항목의 명시적 null을 받아들입니다.
for key in ("urine_albumin_code", "edema_face_code", "edema_hands_code", "edema_abdominal_wall_code",
            "edema_presacral_code", "edema_pretibial_code", "edema_ankle_foot_code", "edema_unspecified_site_code"):
    FEATURES.append(number(key, key, "", ["PRETERM"], 99, 1, source="legacy") | {"enabled": False})

# CPP 원자료에서 기간 기준과 항목 간 중복 범위를 확인하기 전까지 새 검진 폼에서 제외합니다.
# 이전 입력 형식의 파생값도 기존 기록과 호환하되 정정 폼에서는 입력받지 않습니다.
for feature in FEATURES:
    if feature["key"] in {
        "previous_perinatal_deaths", "previous_fetal_deaths", "previous_stillbirths", "previous_neonatal_deaths",
        "maternal_age_years", "bmi_kg_m2", "gestational_age_at_visit_weeks",
    }:
        feature["input_hidden"] = True

FEATURE_MAP = {feature["key"]: feature for feature in FEATURES}


def available_for_version(spec, version):
    if version == LEGACY_FEATURE_SCHEMA_VERSION:
        return spec["source"] == "legacy" or (
            spec["source"] == "visit" and spec["key"] not in {"hemoglobin_g_dl", "hematocrit_percent"}
        )
    return spec["source"] != "legacy"

# 정정 폼도 서버와 같은 버전별 항목을 사용합니다.
for feature in FEATURES:
    feature["supported_versions"] = [
        version for version in (LEGACY_FEATURE_SCHEMA_VERSION, FEATURE_SCHEMA_VERSION)
        if available_for_version(feature, version)
    ]

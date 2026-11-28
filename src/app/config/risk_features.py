"""잠정 입력 계약. 정상 범위·위험 기준이 아닌 자료형/단위만 정의합니다."""
FEATURE_SCHEMA_VERSION = "draft-v1"
KINDS = ("MATERNAL", "PRETERM")


def number(key, label, unit, groups, maximum, step=0.1):
    return dict(key=key, label=label, unit=unit, groups=groups, enabled=True, minimum=0, maximum=maximum, step=step)


FEATURES = [
    number("maternal_age_years", "산모 나이", "세", ["MATERNAL", "PRETERM"], 120, 1),
    number("systolic_bp_mmhg", "수축기 혈압", "mmHg", ["MATERNAL", "PRETERM"], 400),
    number("diastolic_bp_mmhg", "이완기 혈압", "mmHg", ["MATERNAL", "PRETERM"], 400),
    number("temperature_c", "체온", "°C", ["MATERNAL"], 60),
    number("heart_rate_bpm", "산모 심박수", "회/분", ["MATERNAL"], 400),
    number("bmi_kg_m2", "체질량지수", "kg/m²", ["MATERNAL"], 150),
    number("hba1c_percent", "당화혈색소", "%", ["MATERNAL"], 100),
    number("fasting_glucose_mg_dl", "공복 혈당", "mg/dL", ["MATERNAL"], 2000),
    number("maternal_weight_kg", "검진 당시 체중", "kg", ["PRETERM"], 500),
    number("gestational_age_at_visit_weeks", "검진 당시 임신 주수", "주", ["PRETERM"], 50),
    number("parity", "이전 출산 횟수", "회", ["PRETERM"], 40, 1),
]

for key, label in [
    ("urine_albumin_code", "소변 단백"),
    ("edema_face_code", "얼굴 부종"),
    ("edema_hands_code", "손 부종"),
    ("edema_abdominal_wall_code", "복벽 부종"),
    ("edema_presacral_code", "천골부 부종"),
    ("edema_pretibial_code", "정강이 부종"),
    ("edema_ankle_foot_code", "발목·발 부종"),
    ("edema_unspecified_site_code", "기타 부위 부종"),
]:
    FEATURES.append(dict(key=key, label=label, unit="원자료 코드", groups=["PRETERM"], enabled=False,
        minimum=0, maximum=99, step=1, note="원자료 코드 정의 확정 후 입력할 항목입니다."))

FEATURE_MAP = {feature["key"]: feature for feature in FEATURES}

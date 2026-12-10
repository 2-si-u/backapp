"""조산 위험 신호의 규칙 기반 분류.

의학적 검증 전의 시제품 기준이며 확률·진단이 아닙니다. 산부인과 전문의 검토가 필요합니다.
저장하지 않고 조회할 때마다 계산하므로 risk_prediction_runs(모델 결과)와 섞이지 않습니다.
"""
from datetime import datetime, timedelta

from sqlalchemy import select, func

from app.model.fetus_model import Fetus
from app.model.pregnancy_baseline_model import PregnancyBaseline
from app.model.pregnancy_record_model import PregnancyRecord
from app.model.pregnancy_symptom_model import PregnancySymptom
from app.model.prenatal_record_model import PrenatalRecord
from app.service.doctor_patient_service import pregnancy_active, KST
from app.service.doctor_record_service import DoctorRecordService

RULE_VERSION = "preterm-rules-draft-1"
SYMPTOM_DAYS = 7
BP_DAYS = 14
ROUTINE, CONSULT, TODAY, NOW = range(4)
LEVELS = ("NO_SIGNAL", "NEXT_VISIT", "SAME_DAY", "URGENT")
SYMPTOM_LABELS = {
    "MORNING_SICKNESS": "입덧", "HEADACHE": "두통", "ABDOMINAL_PAIN": "복통", "BACK_PAIN": "허리 통증",
    "EDEMA": "부종", "FATIGUE": "피로감", "DIZZINESS": "어지러움", "HEARTBURN": "속쓰림",
    "FETAL_MOVEMENT_CHANGE": "태동 변화", "SLEEP_PROBLEM": "수면 문제", "ETC": "기타",
}


def evaluate(*, gest_weeks, prior_preterm, fetus_count, blood_pressure, diary):
    """blood_pressure: (날짜, 수축기, 이완기) 또는 None. diary: [(날짜, 증상 코드 집합)]."""
    reasons = []

    def add(level, text):
        reasons.append({"level": LEVELS[level], "rank": level, "text": text})

    preterm_window = gest_weeks < 37
    seen = {}
    for day, codes in sorted(diary):
        for code in codes:
            seen[code] = day

    if "FETAL_MOVEMENT_CHANGE" in seen:
        add(NOW, f"태동 변화 ({seen['FETAL_MOVEMENT_CHANGE']:%m.%d} 기록)")
    both = [day for day, codes in diary if {"ABDOMINAL_PAIN", "BACK_PAIN"} <= set(codes)]
    if preterm_window and both:
        add(TODAY, f"복통과 허리 통증이 함께 기록됨 ({max(both):%m.%d})")

    if blood_pressure:
        day, systolic, diastolic = blood_pressure
        high = (systolic or 0) >= 140 or (diastolic or 0) >= 90
        severe = (systolic or 0) >= 160 or (diastolic or 0) >= 110
        values = f"{'-' if systolic is None else f'{systolic:g}'}/{'-' if diastolic is None else f'{diastolic:g}'}, {day:%m.%d} 검진"
        if severe:
            add(NOW, f"매우 높은 혈압 ({values})")
        elif high and ({"HEADACHE", "EDEMA"} & set(seen)):
            add(NOW, f"높은 혈압 ({values})에 두통 또는 부종 동반")
        elif high:
            add(TODAY, f"높은 혈압 ({values})")

    if preterm_window and prior_preterm:
        add(CONSULT, f"과거 조산 {prior_preterm}회")
    if preterm_window and fetus_count >= 2:
        add(CONSULT, f"다태임신 (태아 {fetus_count}명)")
    others = [label for code, label in SYMPTOM_LABELS.items() if code in seen and code != "FETAL_MOVEMENT_CHANGE"]
    if others:
        add(CONSULT, "일지 증상: " + ", ".join(others))

    reasons.sort(key=lambda reason: -reason["rank"])
    level = reasons[0]["rank"] if reasons else ROUTINE
    return {"level": LEVELS[level], "reasons": [{"level": r["level"], "text": r["text"]} for r in reasons]}


class PretermTriageService:
    def __init__(self, db):
        self.db = db

    async def assess(self, doctor_id, pregnancy_id):
        pregnancy = await DoctorRecordService(self.db).require_care(doctor_id, pregnancy_id)
        if not pregnancy_active(pregnancy):
            return {"available": False, "rule_version": RULE_VERSION}
        now = datetime.now(KST)
        today = now.date()
        gest_days = (today - pregnancy.pregnancy_gestational_reference.astimezone(KST).date()).days

        fetus_count = await self.db.scalar(select(func.count()).select_from(Fetus).where(Fetus.pregnancy_id == pregnancy_id))

        # 검진은 기존 정책대로 본인이 작성한 것만 사용합니다.
        records = (await self.db.scalars(select(PrenatalRecord).where(
            PrenatalRecord.pregnancy_id == pregnancy_id, PrenatalRecord.doctor_id == doctor_id,
            PrenatalRecord.pren_record_visited_at >= now - timedelta(days=BP_DAYS),
        ).order_by(PrenatalRecord.pren_record_visited_at.desc(), PrenatalRecord.id.desc()))).all()
        blood_pressure = None
        for record in records:
            values = record.feature_values or {}
            pair = values.get("systolic_bp_mmhg"), values.get("diastolic_bp_mmhg")
            if pair != (None, None):
                blood_pressure = (record.pren_record_visited_at.astimezone(KST).date(), *pair)
                break

        start = datetime.combine(today - timedelta(days=SYMPTOM_DAYS - 1), datetime.min.time(), tzinfo=KST)
        rows = (await self.db.execute(
            select(PregnancyRecord.id, PregnancyRecord.preg_record_date, PregnancySymptom.preg_symptoms_type)
            .outerjoin(PregnancySymptom, PregnancySymptom.pregnancy_record_id == PregnancyRecord.id)
            .where(PregnancyRecord.pregnancy_id == pregnancy_id,
                PregnancyRecord.preg_record_date >= start, PregnancyRecord.preg_record_date <= now))).all()
        diary = {}
        for record_id, recorded_at, symptom in rows:
            entry = diary.setdefault(record_id, (recorded_at.astimezone(KST).date(), set()))
            if symptom:
                entry[1].add(symptom)

        baseline = await self.db.get(PregnancyBaseline, pregnancy_id)
        result = evaluate(gest_weeks=gest_days / 7, prior_preterm=baseline.previous_preterm_births if baseline else None,
            fetus_count=fetus_count, blood_pressure=blood_pressure, diary=list(diary.values()))
        missing = ["자궁경부 길이", "태아 섬유결합소", "질 출혈·양수·규칙적 수축 여부"]
        if blood_pressure is None:
            missing.insert(0, f"최근 {BP_DAYS}일 혈압")
        if not diary:
            missing.insert(0, f"최근 {SYMPTOM_DAYS}일 증상일지")
        return {"available": True, "rule_version": RULE_VERSION, **result, "missing": missing,
            "gestational_weeks": gest_days // 7, "gestational_days": gest_days % 7,
            "diary_count": len(diary), "assessed_at": now.isoformat()}

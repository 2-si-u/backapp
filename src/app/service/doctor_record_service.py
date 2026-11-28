import hashlib
import json
from datetime import datetime, time, timezone
from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from app.config.risk_features import FEATURES, FEATURE_SCHEMA_VERSION, KINDS
from app.model.pregnancy_model import Pregnancy
from app.model.user_model import User
from app.model.fetus_model import Fetus
from app.model.pregnancy_care_link_model import PregnancyCareLink as Link
from app.model.prenatal_record_model import PrenatalRecord
from app.model.risk_analysis_model import RiskPredictionRun, RiskReviewNote
from app.service.doctor_patient_service import pregnancy_active, KST


def review_data(note, kind):
    return {"risk_kind": kind, "note_text": note.note_text if note else "", "checked_items": note.checked_items if note else [],
        "version": note.version if note else 0, "updated_at": note.updated_at.isoformat() if note else None}


def prediction_data(run, kind):
    return {"id": run.id if run else None, "risk_kind": kind, "status": run.status if run else "NOT_CONFIGURED",
        "feature_schema_version": run.feature_schema_version if run else None,
        "input_snapshot": run.input_snapshot if run else None,
        "created_at": run.created_at.isoformat() if run else None,
        "model_version": run.model_version if run else None, "output_kind": run.output_kind if run else None,
        "output_definition": run.output_definition if run else None, "probability": run.probability if run else None,
        "score_0_100": run.score_0_100 if run else None, "predicted_at": run.predicted_at.isoformat() if run and run.predicted_at else None,
        "explanation": run.explanation_payload if run else None}


class DoctorRecordService:
    def __init__(self, db):
        self.db = db

    async def require_care(self, doctor_id, pregnancy_id, write=False):
        query = select(Link).where(Link.doctor_id == doctor_id, Link.pregnancy_id == pregnancy_id,
            Link.preg_care_link_status.is_(True), Link.preg_care_link_request_status == "APPROVED",
            Link.preg_care_link_revoked_at.is_(None)).order_by(Link.id).limit(1)
        if write:
            query = query.with_for_update()
        link = await self.db.scalar(query)
        if not link:
            raise HTTPException(404, "접근 가능한 담당 임신을 찾을 수 없습니다.")
        query = select(Pregnancy).where(Pregnancy.id == pregnancy_id)
        pregnancy = await self.db.scalar(query.with_for_update() if write else query)
        owner = await self.db.get(User, pregnancy.user_id) if pregnancy else None
        if not pregnancy or not owner or not owner.user_status or owner.user_deleted_at:
            raise HTTPException(404, "접근 가능한 산모를 찾을 수 없습니다.")
        if write and not pregnancy_active(pregnancy):
            raise HTTPException(409, "관리가 종료된 임신은 읽기 전용입니다.")
        return pregnancy

    async def create(self, doctor_id, pregnancy_id, values):
        await self.require_care(doctor_id, pregnancy_id, write=True)
        key = str(values.submission_key)
        payload = values.model_dump(mode="json", exclude={"submission_key"})
        fingerprint = hashlib.sha256(json.dumps(payload, sort_keys=True, ensure_ascii=False).encode()).hexdigest()
        existing = await self.db.scalar(select(PrenatalRecord).where(PrenatalRecord.doctor_id == doctor_id, PrenatalRecord.submission_key == key))
        if existing:
            if existing.payload_hash != fingerprint or existing.pregnancy_id != pregnancy_id:
                raise HTTPException(409, "다른 내용에 이미 사용된 저장 요청입니다.")
            return {"id": existing.id, "prediction_status": "NOT_CONFIGURED"}
        if values.fetus_id:
            fetus = await self.db.get(Fetus, values.fetus_id)
            if not fetus or fetus.pregnancy_id != pregnancy_id:
                raise HTTPException(422, "해당 임신의 태아를 선택해 주세요.")
        record = PrenatalRecord(pregnancy_id=pregnancy_id, fetus_id=values.fetus_id, doctor_id=doctor_id,
            pren_record_title=values.title, pren_record_visited_at=datetime.combine(values.visit_date, time.min, tzinfo=KST),
            pren_record_examination_notes=values.notes, pren_record_test_results=values.test_results,
            feature_schema_version=FEATURE_SCHEMA_VERSION, feature_values=values.features, submission_key=key, payload_hash=fingerprint)
        self.db.add(record)
        try:
            await self.db.flush()
            for kind in KINDS:
                # 실제 모델은 호출하지 않습니다. 결측은 null로 보존합니다.
                snapshot = {spec["key"]: values.features.get(spec["key"]) for spec in FEATURES if kind in spec["groups"]}
                self.db.add(RiskPredictionRun(prenatal_record_id=record.id, risk_kind=kind, status="NOT_CONFIGURED",
                    feature_schema_version=FEATURE_SCHEMA_VERSION, input_snapshot=snapshot))
                self.db.add(RiskReviewNote(prenatal_record_id=record.id, doctor_id=doctor_id, risk_kind=kind))
            await self.db.commit()
        except IntegrityError:
            await self.db.rollback()
            raise HTTPException(409, "저장 요청이 이미 처리됐습니다. 기록 목록을 확인해 주세요.") from None
        return {"id": record.id, "prediction_status": "NOT_CONFIGURED"}

    async def records(self, doctor_id, pregnancy_id):
        await self.require_care(doctor_id, pregnancy_id)
        records = (await self.db.scalars(select(PrenatalRecord).where(PrenatalRecord.pregnancy_id == pregnancy_id,
            PrenatalRecord.doctor_id == doctor_id).order_by(PrenatalRecord.pren_record_visited_at.desc(), PrenatalRecord.id.desc()).limit(100))).all()
        ids = [record.id for record in records]
        runs, notes = {}, {}
        if ids:
            for run in (await self.db.scalars(select(RiskPredictionRun).where(RiskPredictionRun.prenatal_record_id.in_(ids)).order_by(RiskPredictionRun.id))).all():
                runs[(run.prenatal_record_id, run.risk_kind)] = run
            for note in (await self.db.scalars(select(RiskReviewNote).where(RiskReviewNote.prenatal_record_id.in_(ids), RiskReviewNote.doctor_id == doctor_id))).all():
                notes[(note.prenatal_record_id, note.risk_kind)] = note
        return {"records": [{"id": r.id, "pregnancy_id": r.pregnancy_id, "title": r.pren_record_title,
            "visited_at": r.pren_record_visited_at.astimezone(KST).isoformat(), "notes": r.pren_record_examination_notes or "",
            "test_results": r.pren_record_test_results or "", "feature_values": r.feature_values,
            "feature_schema_version": r.feature_schema_version,
            "predictions": [prediction_data(runs.get((r.id, kind)), kind) for kind in KINDS],
            "reviews": [review_data(notes.get((r.id, kind)), kind) for kind in KINDS]} for r in reversed(records)], "limit": 100}

    async def save_review(self, doctor_id, pregnancy_id, record_id, kind, values):
        await self.require_care(doctor_id, pregnancy_id, write=True)
        record = await self.db.scalar(select(PrenatalRecord).where(PrenatalRecord.id == record_id,
            PrenatalRecord.pregnancy_id == pregnancy_id, PrenatalRecord.doctor_id == doctor_id).with_for_update())
        if not record:
            raise HTTPException(404, "본인이 작성한 검진을 찾을 수 없습니다.")
        note = await self.db.scalar(select(RiskReviewNote).where(RiskReviewNote.prenatal_record_id == record_id,
            RiskReviewNote.doctor_id == doctor_id, RiskReviewNote.risk_kind == kind).with_for_update())
        if (note.version if note else 0) != values.expected_version:
            raise HTTPException(409, "검토 내용이 변경됐습니다. 새로고침 후 다시 확인해 주세요.")
        if not note:
            note = RiskReviewNote(prenatal_record_id=record_id, doctor_id=doctor_id, risk_kind=kind, version=0)
            self.db.add(note)
        note.note_text = values.note_text
        note.checked_items = list(dict.fromkeys(values.checked_items))
        note.version += 1
        note.updated_at = datetime.now(timezone.utc)
        await self.db.commit()
        return review_data(note, kind)

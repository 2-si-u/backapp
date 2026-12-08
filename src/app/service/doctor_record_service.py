import hashlib
import json
from datetime import datetime, time, timezone
from fastapi import HTTPException
from sqlalchemy import select, func, tuple_
from sqlalchemy.exc import IntegrityError
from app.config.risk_features import FEATURES, FEATURE_SCHEMA_VERSION, KINDS
from app.model.pregnancy_model import Pregnancy
from app.model.user_model import User
from app.model.fetus_model import Fetus
from app.model.pregnancy_care_link_model import PregnancyCareLink as Link
from app.model.prenatal_record_model import PrenatalRecord
from app.model.reservation_model import Reservation
from app.model.prenatal_record_revision_model import PrenatalRecordRevision as Revision
from app.config.record_snapshots import record_snapshot, snapshot_changes
from app.model.risk_analysis_model import RiskPredictionRun, RiskReviewNote
from app.service.appointment_notification_service import add_appointment_notification, deliver_appointment_push
from app.service.doctor_patient_service import pregnancy_active, KST
from app.service.user_notification_service import add_user_notification, queue_notification_push


def review_data(note, kind, record_version=1):
    return {"risk_kind": kind, "record_version": record_version, "note_text": note.note_text if note else "", "checked_items": note.checked_items if note else [],
        "version": note.version if note else 0, "updated_at": note.updated_at.isoformat() if note else None}


def prediction_data(run, kind):
    return {"id": run.id if run else None, "record_version": run.record_version if run else None, "risk_kind": kind, "status": run.status if run else "NOT_CONFIGURED",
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

    async def recent_records(self, doctor_id):
        managed = select(Link.id).where(
            Link.doctor_id == doctor_id, Link.pregnancy_id == Pregnancy.id,
            Link.preg_care_link_status.is_(True), Link.preg_care_link_request_status == "APPROVED",
            Link.preg_care_link_revoked_at.is_(None),
        ).exists()
        rows = (await self.db.execute(
            select(PrenatalRecord.id, PrenatalRecord.pregnancy_id, PrenatalRecord.pren_record_title,
                PrenatalRecord.pren_record_visited_at, User.user_name)
            .join(Pregnancy, PrenatalRecord.pregnancy_id == Pregnancy.id)
            .join(User, Pregnancy.user_id == User.id)
            .where(PrenatalRecord.doctor_id == doctor_id, managed,
                User.user_status.is_(True), User.user_deleted_at.is_(None))
            .order_by(PrenatalRecord.pren_record_visited_at.desc(), PrenatalRecord.id.desc()).limit(5)
        )).all()
        return {"limit": 5, "items": [{
            "id": row.id, "pregnancy_id": row.pregnancy_id, "title": row.pren_record_title,
            "visited_at": row.pren_record_visited_at.astimezone(KST).isoformat(), "mother_name": row.user_name,
        } for row in rows]}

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
            raise HTTPException(409, "종료된 임신은 읽기 전용입니다.")
        return pregnancy

    async def create(self, doctor_id, pregnancy_id, values, background=None):
        pregnancy = await self.require_care(doctor_id, pregnancy_id, write=True)
        key = str(values.submission_key)
        payload = values.model_dump(mode="json", exclude={"submission_key", "next_appointment"})
        if values.next_appointment is not None:
            payload["next_appointment"] = values.next_appointment.model_dump(mode="json")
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
        if values.next_appointment is not None:
            from app.service.doctor_appointment_service import require_future
            require_future(values.next_appointment.scheduled_at)
        record = PrenatalRecord(pregnancy_id=pregnancy_id, fetus_id=values.fetus_id, doctor_id=doctor_id,
            pren_record_title=values.title, pren_record_visited_at=datetime.combine(values.visit_date, time.min, tzinfo=KST),
            pren_record_examination_notes=values.notes, pren_record_test_results=values.test_results,
            feature_schema_version=FEATURE_SCHEMA_VERSION, feature_values=values.features, submission_key=key, payload_hash=fingerprint)
        self.db.add(record)
        appointment_notice = None
        try:
            await self.db.flush()
            record_notice = add_user_notification(
                self.db, pregnancy.user_id, "PRENATAL_RECORD_CREATED", "새 검진기록이 등록됐어요",
                "진료기록에서 새 검진기록을 확인할 수 있어요.",
                f"/pregnancies/{pregnancy_id}/records/{record.id}",
            )
            self.db.add(Revision(prenatal_record_id=record.id, record_version=1, doctor_id=doctor_id,
                snapshot=record_snapshot(record), reason="최초 기록"))
            for kind in KINDS:
                # 실제 모델은 호출하지 않습니다. 결측은 null로 보존합니다.
                snapshot = {spec["key"]: values.features.get(spec["key"]) for spec in FEATURES if kind in spec["groups"]}
                self.db.add(RiskPredictionRun(prenatal_record_id=record.id, risk_kind=kind, status="NOT_CONFIGURED",
                    feature_schema_version=FEATURE_SCHEMA_VERSION, input_snapshot=snapshot))
                self.db.add(RiskReviewNote(prenatal_record_id=record.id, doctor_id=doctor_id, risk_kind=kind))
            if values.next_appointment is not None:
                from app.service.doctor_appointment_service import fingerprint as appointment_fingerprint
                appointment = values.next_appointment
                self.db.add(Reservation(
                    doctor_id=doctor_id, pregnancy_id=pregnancy_id,
                    reservations_date=appointment.scheduled_at, reservations_about=appointment.title,
                    reservation_memo=appointment.memo, submission_key=key,
                    payload_hash=appointment_fingerprint(appointment),
                ))
                appointment_notice = add_appointment_notification(self.db, pregnancy, appointment.scheduled_at)
            await self.db.commit()
        except IntegrityError:
            await self.db.rollback()
            raise HTTPException(409, "저장 요청이 이미 처리됐습니다. 기록 목록을 확인해 주세요.") from None
        queue_notification_push(background, record_notice)
        if appointment_notice is not None and background is not None:
            background.add_task(deliver_appointment_push, appointment_notice.user_id, appointment_notice.id)
        return {"id": record.id, "prediction_status": "NOT_CONFIGURED"}

    async def records(self, doctor_id, pregnancy_id):
        await self.require_care(doctor_id, pregnancy_id)
        records = (await self.db.scalars(select(PrenatalRecord).where(PrenatalRecord.pregnancy_id == pregnancy_id,
            PrenatalRecord.doctor_id == doctor_id).order_by(PrenatalRecord.pren_record_visited_at.desc(), PrenatalRecord.id.desc()).limit(100))).all()
        return {"records": list(reversed(await self.serialize_records(doctor_id, records))), "limit": 100}

    async def serialize_records(self, doctor_id, records):
        ids = [record.id for record in records]
        versions = [(record.id, record.record_version) for record in records]
        runs, notes = {}, {}
        if ids:
            # None은 별도 열람 승인 검증 후에만 사용하며, 소견은 각 기록의 원 작성자 것으로 제한합니다.
            owner_condition = RiskReviewNote.doctor_id == doctor_id if doctor_id is not None else tuple_(RiskReviewNote.prenatal_record_id, RiskReviewNote.doctor_id).in_([(record.id, record.doctor_id) for record in records])
            for run in (await self.db.scalars(select(RiskPredictionRun).where(tuple_(RiskPredictionRun.prenatal_record_id, RiskPredictionRun.record_version).in_(versions)).order_by(RiskPredictionRun.id))).all():
                runs[(run.prenatal_record_id, run.record_version, run.risk_kind)] = run
            for note in (await self.db.scalars(select(RiskReviewNote).where(tuple_(RiskReviewNote.prenatal_record_id, RiskReviewNote.record_version).in_(versions), owner_condition))).all():
                notes[(note.prenatal_record_id, note.record_version, note.risk_kind)] = note
        return [{"id": r.id, "pregnancy_id": r.pregnancy_id, "record_version": r.record_version,
            "updated_at": r.record_updated_at.isoformat() if r.record_updated_at else None, "title": r.pren_record_title,
            "visited_at": r.pren_record_visited_at.astimezone(KST).isoformat(), "notes": r.pren_record_examination_notes or "",
            "test_results": r.pren_record_test_results or "", "feature_values": r.feature_values,
            "feature_schema_version": r.feature_schema_version,
            "predictions": [prediction_data(runs.get((r.id, r.record_version, kind)), kind) for kind in KINDS],
            "reviews": [review_data(notes.get((r.id, r.record_version, kind)), kind, r.record_version) for kind in KINDS]} for r in records]

    async def owned_record(self, doctor_id, pregnancy_id, record_id, write=False, read_lock=False):
        await self.require_care(doctor_id, pregnancy_id, write=write)
        query = select(PrenatalRecord).where(PrenatalRecord.id == record_id,
            PrenatalRecord.pregnancy_id == pregnancy_id, PrenatalRecord.doctor_id == doctor_id)
        record = await self.db.scalar(query.with_for_update() if write else query.with_for_update(read=True) if read_lock else query)
        if not record: raise HTTPException(404, "본인이 작성한 검진을 찾을 수 없습니다.")
        return record

    async def detail(self, doctor_id, pregnancy_id, record_id):
        record = await self.owned_record(doctor_id, pregnancy_id, record_id)
        return (await self.serialize_records(doctor_id, [record]))[0]

    async def correct(self, doctor_id, pregnancy_id, record_id, values):
        record = await self.owned_record(doctor_id, pregnancy_id, record_id, write=True)
        key = str(values.submission_key)
        payload = values.model_dump(mode="json", exclude={"submission_key"})
        digest = hashlib.sha256(json.dumps(payload, sort_keys=True, ensure_ascii=False).encode()).hexdigest()
        existing = await self.db.scalar(select(Revision).where(Revision.doctor_id == doctor_id, Revision.submission_key == key))
        if existing:
            if existing.prenatal_record_id != record_id or existing.payload_hash != digest:
                raise HTTPException(409, "다른 내용에 이미 사용된 정정 요청입니다.")
            return {"id": record.id, "record_version": existing.record_version}
        if record.record_version != values.expected_record_version:
            raise HTTPException(409, "검진이 이미 정정됐습니다. 최신 버전을 확인하고 다시 입력해 주세요.")
        if record.feature_schema_version != values.feature_schema_version:
            raise HTTPException(409, "입력 항목 버전이 달라 이 화면에서 정정할 수 없습니다.")
        visited_at = record.pren_record_visited_at if record.pren_record_visited_at.astimezone(KST).date() == values.visit_date else datetime.combine(values.visit_date, time.min, tzinfo=KST)
        if (record.pren_record_title == values.title and visited_at == record.pren_record_visited_at
            and (record.pren_record_examination_notes or "") == values.notes and (record.pren_record_test_results or "") == values.test_results
            and record.feature_values == values.features):
            raise HTTPException(422, "변경된 검진 내용이 없습니다.")
        initial = await self.db.scalar(select(Revision.id).where(Revision.prenatal_record_id == record.id, Revision.record_version == record.record_version))
        if not initial: raise HTTPException(409, "원본 이력이 없습니다. 검진 이력 마이그레이션을 확인해 주세요.")
        record.pren_record_title = values.title
        record.pren_record_visited_at = visited_at
        record.pren_record_examination_notes = values.notes
        record.pren_record_test_results = values.test_results
        record.feature_values = dict(values.features)
        record.record_version += 1
        record.record_updated_at = datetime.now(timezone.utc)
        self.db.add(Revision(prenatal_record_id=record.id, record_version=record.record_version, doctor_id=doctor_id,
            snapshot=record_snapshot(record), reason=values.correction_reason, submission_key=key, payload_hash=digest))
        for kind in KINDS:
            snapshot = {spec["key"]: values.features.get(spec["key"]) for spec in FEATURES if kind in spec["groups"]}
            self.db.add(RiskPredictionRun(prenatal_record_id=record.id, record_version=record.record_version, risk_kind=kind,
                status="NOT_CONFIGURED", feature_schema_version=record.feature_schema_version, input_snapshot=snapshot))
            self.db.add(RiskReviewNote(prenatal_record_id=record.id, doctor_id=doctor_id, risk_kind=kind, record_version=record.record_version))
        try: await self.db.commit()
        except IntegrityError:
            await self.db.rollback()
            raise HTTPException(409, "정정 요청이 이미 처리됐습니다. 최신 이력을 확인해 주세요.") from None
        return {"id": record.id, "record_version": record.record_version}

    async def history(self, doctor_id, pregnancy_id, record_id, page, page_size):
        record = await self.owned_record(doctor_id, pregnancy_id, record_id, read_lock=True)
        return await self._history_data(record, page, page_size)

    async def _history_data(self, record, page, page_size):
        # 호출 측에서 담당 권한 또는 별도 열람 승인을 검증한 기록만 전달합니다.
        condition = Revision.prenatal_record_id == record.id
        total = await self.db.scalar(select(func.count()).select_from(Revision).where(condition))
        rows = (await self.db.scalars(select(Revision).where(condition).order_by(Revision.record_version.desc())
            .offset((page - 1) * page_size).limit(page_size))).all()
        versions = [row.record_version for row in rows]
        prior = {}
        if versions:
            for row in (await self.db.scalars(select(Revision).where(Revision.prenatal_record_id == record.id,
                Revision.record_version.in_([version - 1 for version in versions if version > 1])))).all():
                prior[row.record_version] = row.snapshot
        runs, notes = {}, {}
        if versions:
            for run in (await self.db.scalars(select(RiskPredictionRun).where(RiskPredictionRun.prenatal_record_id == record.id,
                RiskPredictionRun.record_version.in_(versions)).order_by(RiskPredictionRun.id))).all():
                runs.setdefault(run.record_version, []).append(prediction_data(run, run.risk_kind))
            for note in (await self.db.scalars(select(RiskReviewNote).where(RiskReviewNote.prenatal_record_id == record.id,
                RiskReviewNote.doctor_id == record.doctor_id, RiskReviewNote.record_version.in_(versions)))).all():
                notes.setdefault(note.record_version, []).append(review_data(note, note.risk_kind, note.record_version))
        return {"current_version": record.record_version, "page": page, "page_size": page_size, "total": total,
            "revisions": [{"id": row.id, "record_version": row.record_version, "reason": row.reason,
                "created_at": row.created_at.isoformat(), "snapshot": row.snapshot,
                "changes": snapshot_changes(prior[row.record_version - 1], row.snapshot) if row.record_version - 1 in prior else [],
                "predictions": runs.get(row.record_version, []), "reviews": notes.get(row.record_version, [])} for row in rows]}

    async def save_review(self, doctor_id, pregnancy_id, record_id, kind, values):
        await self.require_care(doctor_id, pregnancy_id, write=True)
        record = await self.db.scalar(select(PrenatalRecord).where(PrenatalRecord.id == record_id,
            PrenatalRecord.pregnancy_id == pregnancy_id, PrenatalRecord.doctor_id == doctor_id).with_for_update())
        if not record:
            raise HTTPException(404, "본인이 작성한 검진을 찾을 수 없습니다.")
        if record.record_version != values.expected_record_version:
            raise HTTPException(409, "검진이 정정됐습니다. 최신 검진 버전에서 소견을 다시 확인해 주세요.")
        note = await self.db.scalar(select(RiskReviewNote).where(RiskReviewNote.prenatal_record_id == record_id,
            RiskReviewNote.doctor_id == doctor_id, RiskReviewNote.risk_kind == kind, RiskReviewNote.record_version == record.record_version).with_for_update())
        if (note.version if note else 0) != values.expected_version:
            raise HTTPException(409, "검토 내용이 변경됐습니다. 새로고침 후 다시 확인해 주세요.")
        if not note:
            note = RiskReviewNote(prenatal_record_id=record_id, doctor_id=doctor_id, risk_kind=kind, record_version=record.record_version, version=0)
            self.db.add(note)
        note.note_text = values.note_text
        note.checked_items = list(dict.fromkeys(values.checked_items))
        note.version += 1
        note.updated_at = datetime.now(timezone.utc)
        await self.db.commit()
        return review_data(note, kind, record.record_version)

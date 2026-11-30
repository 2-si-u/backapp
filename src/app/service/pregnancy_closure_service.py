import hashlib
import json
from datetime import datetime, time, timezone
from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from app.model.pregnancy_closure_model import PregnancyClosure as Closure
from app.model.pregnancy_end_request_model import PregnancyEndRequest as Item
from app.model.pregnancy_model import Pregnancy
from app.model.fetus_model import Fetus
from app.model.doctor_model import Doctor
from app.model.pregnancy_care_link_model import PregnancyCareLink as Link
from app.service.doctor_record_service import DoctorRecordService
from app.service.doctor_patient_service import pregnancy_active, KST


def closure_fingerprint(values):
    payload = {"items": sorted([item.model_dump(mode="json") for item in values.items], key=lambda item: item["fetus_id"]), "note": values.note}
    return hashlib.sha256(json.dumps(payload, sort_keys=True, ensure_ascii=False).encode()).hexdigest()


def resulting_status(items):
    # 출산·유산 등 모든 종료는 BIRTH로 통일합니다. 종료 종류는 종료 신청의 outcome으로 구분합니다.
    return "BIRTH"


class PregnancyClosureService:
    def __init__(self, db):
        self.db = db
        self.care = DoctorRecordService(db)

    async def serialize(self, closure):
        items = (await self.db.execute(select(Item, Fetus.fetus_name).join(Fetus, Item.fetus_id == Fetus.id)
            .where(Item.closure_id == closure.id).order_by(Item.fetus_id))).all()
        doctor = await self.db.get(Doctor, closure.doctor_id)
        return {"id": closure.id, "pregnancy_id": closure.pregnancy_id, "status": closure.status,
            "doctor_name": doctor.doctor_name if doctor else "", "doctor_hospital": doctor.doctor_hospital if doctor else "",
            "requested_at": closure.requested_at.isoformat(), "note": closure.note,
            "reviewed_at": closure.reviewed_at.isoformat() if closure.reviewed_at else None,
            "decision_note": closure.decision_note, "items": [{"fetus_id": row.fetus_id, "fetus_name": name,
                "outcome": row.preg_end_request_outcome, "ended_on": row.preg_end_request_ended_on.astimezone(KST).date().isoformat()}
                for row, name in items]}

    async def context(self, doctor_id, pregnancy_id):
        pregnancy = await self.care.require_care(doctor_id, pregnancy_id)
        fetuses = (await self.db.scalars(select(Fetus).where(Fetus.pregnancy_id == pregnancy_id).order_by(Fetus.id))).all()
        # 태아별 종료 신청 진행 상태 (CONSIDERING: 검토중, ACCEPT: 종료됨). 없으면 None
        end_status = {fetus_id: status for fetus_id, status in (await self.db.execute(
            select(Item.fetus_id, Item.preg_end_request_status).where(Item.fetus_id.in_([f.id for f in fetuses]),
                Item.preg_end_request_status.in_(["CONSIDERING", "ACCEPT"])))).all()}
        own = (await self.db.scalars(select(Closure).where(Closure.pregnancy_id == pregnancy_id, Closure.doctor_id == doctor_id)
            .order_by(Closure.id.desc()).limit(50))).all()
        pending = await self.db.scalar(select(Closure.id).where(Closure.pregnancy_id == pregnancy_id, Closure.status == "CONSIDERING"))
        # 이전 방식의 태아별 수락/검토 기록을 자동 확정하거나 덮어쓰지 않습니다.
        legacy = await self.db.scalar(select(Item.id).join(Fetus, Item.fetus_id == Fetus.id).where(
            Fetus.pregnancy_id == pregnancy_id, Item.closure_id.is_(None), Item.doctor_id.is_not(None),
            Item.preg_end_request_status.in_(["ACCEPT", "CONSIDERING"])).limit(1))
        # doctor_id가 없는 행은 산모가 신청한 종료 요청입니다. 이전 방식 기록이 아니므로 위 검사에서는 제외하고,
        # 태아 단위로는 create()에서 검토중(CONSIDERING)이거나 이미 종료(ACCEPT)된 태아만 막습니다.
        return {"active": pregnancy_active(pregnancy), "pregnancy_status": pregnancy.pregnancy_status,
            "ended_on": pregnancy.pregnancy_ended_on.astimezone(KST).date().isoformat() if pregnancy.pregnancy_ended_on else None,
            "fetuses": [{"id": f.id, "name": f.fetus_name, "end_status": end_status.get(f.id)} for f in fetuses],
            "has_pending": pending is not None,
            "legacy_review_required": legacy is not None, "requests": [await self.serialize(row) for row in own], "limit": 50}

    async def create(self, doctor_id, pregnancy_id, values):
        await self.care.require_care(doctor_id, pregnancy_id, write=True)
        key, digest = str(values.submission_key), closure_fingerprint(values)
        existing = await self.db.scalar(select(Closure).where(Closure.doctor_id == doctor_id, Closure.submission_key == key))
        if existing:
            if existing.pregnancy_id != pregnancy_id or existing.payload_hash != digest:
                raise HTTPException(409, "다른 내용에 이미 사용된 저장 요청입니다.")
            return await self.serialize(existing)
        context = await self.context(doctor_id, pregnancy_id)
        if context["has_pending"] or context["legacy_review_required"]:
            raise HTTPException(409, "이미 확인 중이거나 이전 종료 기록이 있습니다. 최신 상태를 확인해 주세요.")
        # 종료 신청은 태아별로 받으므로 이 임신에 속한 태아 중 일부만 요청할 수 있습니다.
        if not {item.fetus_id for item in values.items} <= {f["id"] for f in context["fetuses"]}:
            raise HTTPException(422, "이 임신에 등록되지 않은 태아가 포함되어 있습니다.")
        # 산모 또는 다른 요청으로 종료 신청이 검토중(CONSIDERING)이거나 이미 종료(ACCEPT)된 태아는 다시 요청할 수 없습니다.
        open_item = await self.db.scalar(select(Item.id).where(
            Item.fetus_id.in_([item.fetus_id for item in values.items]),
            Item.preg_end_request_status.in_(["CONSIDERING", "ACCEPT"])).limit(1))
        if open_item is not None:
            raise HTTPException(409, "종료 신청이 검토 중이거나 이미 종료된 태아가 있어 요청할 수 없습니다. 최신 상태를 확인해 주세요.")
        closure = Closure(pregnancy_id=pregnancy_id, doctor_id=doctor_id, note=values.note, submission_key=key, payload_hash=digest)
        self.db.add(closure)
        try:
            await self.db.flush()
            for item in values.items:
                self.db.add(Item(closure_id=closure.id, doctor_id=doctor_id, fetus_id=item.fetus_id,
                    preg_end_request_outcome=item.outcome, preg_end_request_ended_on=datetime.combine(item.ended_on, time.min, tzinfo=KST),
                    preg_end_request_status="CONSIDERING"))
            await self.db.commit()
        except IntegrityError:
            await self.db.rollback()
            raise HTTPException(409, "다른 종료 요청이 처리됐습니다. 최신 목록을 확인해 주세요.") from None
        await self.db.refresh(closure)
        return await self.serialize(closure)

    async def cancel(self, doctor_id, pregnancy_id, closure_id):
        await self.care.require_care(doctor_id, pregnancy_id, write=True)
        closure = await self.db.scalar(select(Closure).where(Closure.id == closure_id, Closure.pregnancy_id == pregnancy_id,
            Closure.doctor_id == doctor_id).with_for_update())
        if not closure:
            raise HTTPException(404, "본인이 작성한 종료 요청을 찾을 수 없습니다.")
        if closure.status != "CONSIDERING":
            raise HTTPException(409, "이미 처리된 종료 요청입니다.")
        closure.status = "CANCELLED"
        closure.reviewed_at = datetime.now(timezone.utc)
        for item in (await self.db.scalars(select(Item).where(Item.closure_id == closure.id))).all():
            item.preg_end_request_status = "CANCELLED"
        await self.db.commit()
        return await self.serialize(closure)

    async def maternal_list(self, user_id):
        rows = (await self.db.scalars(select(Closure).join(Pregnancy, Closure.pregnancy_id == Pregnancy.id)
            .where(Pregnancy.user_id == user_id).order_by((Closure.status == "CONSIDERING").desc(), Closure.id.desc()).limit(100))).all()
        return {"requests": [await self.serialize(row) for row in rows], "limit": 100}

    async def decide(self, user_id, pregnancy_id, closure_id, values):
        # 산모 결정은 임신 → 묶음 순서로 잠급니다. 의료진은 연결 → 임신 → 묶음 순서입니다.
        pregnancy = await self.db.scalar(select(Pregnancy).where(Pregnancy.id == pregnancy_id,
            Pregnancy.user_id == user_id).with_for_update())
        if not pregnancy:
            raise HTTPException(404, "본인의 임신 정보를 찾을 수 없습니다.")
        closure = await self.db.scalar(select(Closure).where(Closure.id == closure_id,
            Closure.pregnancy_id == pregnancy_id).with_for_update())
        if not closure:
            raise HTTPException(404, "종료 요청을 찾을 수 없습니다.")
        if closure.status != "CONSIDERING" or not pregnancy_active(pregnancy):
            raise HTTPException(409, "이미 처리됐거나 종료된 임신입니다. 최신 내용을 확인해 주세요.")
        if values.decision == "ACCEPT":
            # 세션이 살아 있어도 요청 의료진의 자격/연결이 철회됐다면 확정하지 않습니다.
            doctor = await self.db.get(Doctor, closure.doctor_id)
            link = await self.db.scalar(select(Link.id).where(Link.pregnancy_id == pregnancy_id, Link.doctor_id == closure.doctor_id,
                Link.preg_care_link_status.is_(True), Link.preg_care_link_request_status == "APPROVED", Link.preg_care_link_revoked_at.is_(None)).limit(1))
            if not doctor or not doctor.doctor_status or doctor.doctor_deleted_at or doctor.doctor_review_status != "APPROVED" or not link:
                raise HTTPException(409, "요청 의료진의 승인·연결 상태가 변경되어 확정할 수 없습니다. 반려 후 의료진에게 확인해 주세요.")
        items = (await self.db.scalars(select(Item).where(Item.closure_id == closure.id).order_by(Item.fetus_id))).all()
        if values.decision == "ACCEPT":
            fetus_ids = set((await self.db.scalars(select(Fetus.id).where(Fetus.pregnancy_id == pregnancy_id))).all())
            if not items or not {item.fetus_id for item in items} <= fetus_ids:
                raise HTTPException(409, "태아 정보가 변경됐습니다. 반려 후 의료진에게 재요청을 안내해 주세요.")
            # 종료는 태아별로 확정합니다. 이전에 수락된 종료 신청(다른 묶음·산모 신청 포함)과 이번 묶음을 합쳐
            # 임신의 모든 태아가 종료됐을 때만 임신 상태를 변경합니다.
            accepted = (await self.db.scalars(select(Item).where(Item.fetus_id.in_(fetus_ids),
                Item.preg_end_request_status == "ACCEPT"))).all()
            ended_ids = {item.fetus_id for item in accepted} | {item.fetus_id for item in items}
            if ended_ids >= fetus_ids:
                pregnancy.pregnancy_status = resulting_status(items)
                dates = [item.preg_end_request_ended_on for item in [*accepted, *items] if item.preg_end_request_ended_on]
                pregnancy.pregnancy_ended_on = max(dates)
            # 연결 행은 이력으로 유지합니다. 연결 목록/수락 API가 종료 임신을 제외·차단합니다.
        closure.status = values.decision
        closure.reviewed_at = datetime.now(timezone.utc)
        closure.reviewed_by = user_id
        closure.decision_note = values.note
        for item in items:
            item.preg_end_request_status = values.decision
            item.preg_end_request_confirmed_at = closure.reviewed_at if values.decision == "ACCEPT" else None
        await self.db.commit()
        return await self.serialize(closure)

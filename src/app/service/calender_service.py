from datetime import date, datetime, time, timedelta, timezone

from fastapi import Depends, HTTPException

from app.repository.calender_repository import CalenderRepository, get_calender_repository
from app.schema.calender_schema import (
    CalenderDayResponseDTO, CalenderMonthPrenatalRecordDTO, CalenderMonthResponseDTO,
    CalenderMonthSymptomRecordDTO, CalenderPrenatalRecordDTO, CalenderScheduleCreateDTO,
    CalenderScheduleResponseDTO, CalenderScheduleUpdateDTO, CalenderSymptomRecordDTO,
)

KST = timezone(timedelta(hours=9))  # UTC+9

# 수정 시 null로 바꿀 수 없는 컬럼 (메모/장소만 null 허용)
_NOT_NULL_FIELDS = {"calender_schedule_time", "calender_schedule_title", "calender_push"}


def _day_bounds(day: date) -> tuple[datetime, datetime]:
    # 한국 시간 기준 하루 [00:00, 다음날 00:00)
    start = datetime.combine(day, time.min, KST)
    return start, start + timedelta(days=1)


def _day_start(value: datetime) -> datetime:
    # calenders.calender_date는 해당 날짜의 한국 시간 0시로 저장한다.
    return datetime.combine(value.astimezone(KST).date(), time.min, KST)


def _month_bounds(year: int, month: int) -> tuple[datetime, datetime]:
    start = datetime(year, month, 1, tzinfo=KST)
    end = datetime(year + 1, 1, 1, tzinfo=KST) if month == 12 else datetime(year, month + 1, 1, tzinfo=KST)
    return start, end


def _kst_date(value: datetime) -> date:
    return value.astimezone(KST).date()


def visit_schedule(row, doctor_name=None, doctor_hospital=None):
    # 두 테이블의 기본키가 겹쳐도 기존 캘린더 목록에서 구분할 수 있게 합니다.
    return CalenderScheduleResponseDTO(
        id=-row.id, calender_id=None, reservation_id=row.id, version=row.reservation_version,
        calender_schedule_time=row.reservations_date, calender_schedule_title=row.reservations_about,
        calender_schedule_memo=row.maternal_memo, calender_place=row.maternal_place,
        doctor_name=doctor_name, doctor_hospital=doctor_hospital,
        created_by_mother=row.created_by_mother, calender_push=False,
    )


class CalenderService:
    def __init__(self, repo: CalenderRepository):
        self.repo = repo

    # 본인 소유의 임신 정보가 아니면 존재 여부를 노출하지 않고 404 처리
    async def _get_owned_pregnancy(self, user_id: int, pregnancy_id: int):
        pregnancy = await self.repo.find_owned_pregnancy(pregnancy_id, user_id)
        if pregnancy is None:
            raise HTTPException(status_code=404, detail="임신 정보를 찾을 수 없습니다.")
        return pregnancy

    # 본인 또는 승인된 보호자만 조회할 수 있다(보호자는 읽기 전용). 그 외에는 404 처리
    async def _get_readable_pregnancy(self, user_id: int, pregnancy_id: int):
        pregnancy = await self.repo.find_readable_pregnancy(pregnancy_id, user_id)
        if pregnancy is None:
            raise HTTPException(status_code=404, detail="임신 정보를 찾을 수 없습니다.")
        return pregnancy

    # 종료된 임신에는 일정을 추가·수정·삭제할 수 없고 조회만 가능
    async def _get_writable_pregnancy(self, user_id: int, pregnancy_id: int):
        pregnancy = await self._get_owned_pregnancy(user_id, pregnancy_id)
        if pregnancy.pregnancy_status != "PREBIRTH" or pregnancy.pregnancy_ended_on is not None:
            raise HTTPException(status_code=409, detail="종료된 임신의 일정은 수정할 수 없습니다.")
        return pregnancy

    async def _get_schedule(self, pregnancy_id: int, schedule_id: int):
        found = await self.repo.find_schedule(pregnancy_id, schedule_id)
        if found is None:
            raise HTTPException(status_code=404, detail="일정을 찾을 수 없습니다.")
        return found

    # 1. 일정 등록 (일정 시간의 날짜에 해당하는 캘린더 행을 찾거나 만들어 연결)
    async def create(self, user_id: int, pregnancy_id: int, dto: CalenderScheduleCreateDTO) -> CalenderScheduleResponseDTO:
        await self._get_writable_pregnancy(user_id, pregnancy_id)
        if dto.doctor_id is not None:
            raise HTTPException(422, "개인 일정에는 검진 의료진을 지정할 수 없습니다.")
        calender = await self.repo.get_or_create_calender(pregnancy_id, _day_start(dto.calender_schedule_time))
        schedule = await self.repo.add_schedule(calender.id, **dto.model_dump(exclude={"doctor_id"}))
        await self.repo.save(schedule)
        return CalenderScheduleResponseDTO.model_validate(schedule)

    # 2. 일정 수정 (보낸 필드만, 시간의 날짜가 바뀌면 다른 날짜의 캘린더로 옮긴다)
    async def update(self, user_id: int, pregnancy_id: int, schedule_id: int, dto: CalenderScheduleUpdateDTO) -> CalenderScheduleResponseDTO:
        await self._get_writable_pregnancy(user_id, pregnancy_id)
        schedule, calender = await self._get_schedule(pregnancy_id, schedule_id)
        values = {
            key: value for key, value in dto.model_dump(exclude_unset=True).items()
            if not (value is None and key in _NOT_NULL_FIELDS)
        }
        if values:
            old_calender_id = schedule.calender_id
            new_time = values.get("calender_schedule_time")
            if new_time is not None and _day_start(new_time) != calender.calender_date:
                moved = await self.repo.get_or_create_calender(pregnancy_id, _day_start(new_time))
                values["calender_id"] = moved.id
            schedule = await self.repo.update_schedule(schedule, **values)
            if schedule.calender_id != old_calender_id:
                await self.repo.delete_calender_if_empty(old_calender_id)
            await self.repo.save(schedule)
        return CalenderScheduleResponseDTO.model_validate(schedule)

    # 3. 일정 삭제 (날짜에 일정이 하나도 안 남으면 그 날짜의 캘린더 행도 정리)
    async def delete(self, user_id: int, pregnancy_id: int, schedule_id: int) -> None:
        await self._get_writable_pregnancy(user_id, pregnancy_id)
        schedule, calender = await self._get_schedule(pregnancy_id, schedule_id)
        await self.repo.delete_schedule(schedule)
        await self.repo.delete_calender_if_empty(calender.id)
        await self.repo.save()

    # 4. 월별 조회 (일정 + 진료 기록/증상 일지가 있는 날짜)
    async def schedules_between(self, pregnancy_id, start, end):
        personal = await self.repo.find_schedules_between(pregnancy_id, start, end)
        visits = await self.repo.find_visits_between(pregnancy_id, start, end)
        items = [CalenderScheduleResponseDTO.model_validate(row) for row in personal]
        items.extend(visit_schedule(row, doctor_name, hospital) for row, doctor_name, hospital in visits)
        return sorted(items, key=lambda item: (item.calender_schedule_time, item.id))

    async def cancel_visit(self, user_id, pregnancy_id, reservation_id, expected_version):
        await self._get_writable_pregnancy(user_id, pregnancy_id)
        row = await self.repo.lock_visit(pregnancy_id, reservation_id)
        if row is None:
            raise HTTPException(404, "방문 일정을 찾을 수 없습니다.")
        if row.reservation_version != expected_version or row.reservation_status != "SCHEDULED":
            raise HTTPException(409, "일정이 변경됐습니다. 목록을 다시 확인해 주세요.")
        now = datetime.now(timezone.utc)
        row.reservation_status = "CANCELLED"
        row.reservation_cancelled_at = now
        row.reservation_updated_at = now
        row.reservation_version += 1
        await self.repo.save()

    async def get_month(self, user_id: int, pregnancy_id: int, year: int, month: int) -> CalenderMonthResponseDTO:
        await self._get_readable_pregnancy(user_id, pregnancy_id)
        start, end = _month_bounds(year, month)
        schedules = await self.schedules_between(pregnancy_id, start, end)
        prenatal = await self.repo.find_prenatal_records_between(pregnancy_id, start, end)
        symptoms = await self.repo.find_symptom_records_between(pregnancy_id, start, end)
        return CalenderMonthResponseDTO(
            year=year, month=month,
            schedules=schedules,
            prenatal_records=[
                CalenderMonthPrenatalRecordDTO(
                    id=r.id, pren_record_title=r.pren_record_title, date=_kst_date(r.pren_record_visited_at))
                for r in prenatal
            ],
            symptom_records=[
                CalenderMonthSymptomRecordDTO(id=r.id, symptoms=names, date=_kst_date(r.preg_record_date))
                for r, names in symptoms
            ],
        )

    # 5. 날짜별 상세 (해당 날짜의 일정 + 진료 기록 + 증상 일지, 진료 기록/증상 일지는 읽기 전용)
    async def get_day(self, user_id: int, pregnancy_id: int, day: date) -> CalenderDayResponseDTO:
        await self._get_readable_pregnancy(user_id, pregnancy_id)
        start, end = _day_bounds(day)
        schedules = await self.schedules_between(pregnancy_id, start, end)
        prenatal = await self.repo.find_prenatal_records_between(pregnancy_id, start, end)
        symptoms = await self.repo.find_symptom_records_between(pregnancy_id, start, end)
        return CalenderDayResponseDTO(
            date=day,
            schedules=schedules,
            prenatal_records=[CalenderPrenatalRecordDTO.model_validate(r) for r in prenatal],
            symptom_records=[
                CalenderSymptomRecordDTO(id=r.id, symptoms=names) for r, names in symptoms
            ],
        )


def get_calender_service(repo: CalenderRepository = Depends(get_calender_repository)):
    return CalenderService(repo)

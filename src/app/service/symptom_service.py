from datetime import date, datetime, time, timedelta, timezone

from fastapi import Depends, HTTPException

from app.repository.symptom_repository import SymptomRepository, get_symptom_repository
from app.schema.pregnancy_symptom_schema import (
    SymptomDetailResponseDTO, SymptomItemDTO, SymptomListItemDTO, SymptomListResponseDTO,
    SymptomNeighborDTO, SymptomRecordResponseDTO, SymptomSummaryResponseDTO, SymptomTodayResponseDTO,
    SymptomTodaySaveDTO, SymptomTopDTO, SymptomWeekDayDTO,
    dump_survey_answers, load_intensities,
)

KST = timezone(timedelta(hours=9))  # UTC+9
SURVEY_VERSION = "symptom-v1"       # 설문 양식 버전 (강도 1~5 기록 양식)
RECENT_LIMIT = 3                    # 화면의 "최근 증상 기록"에 보여줄 개수
TOP_SYMPTOM_LIMIT = 4               # "자주 나타난 증상" TOP 개수
WEEK_DAYS = 7                       # 상세 화면 "이번 주 컨디션" 일수

# 컨디션 좋음 -> 나쁨 순서 (평균 컨디션 계산에 사용)
CONDITION_ORDER = ["VERY_GOOD", "GOOD", "NORMAL", "BAD", "VERY_BAD"]


# 반올림(0.5는 올림): 평균 컨디션 계산용
def _round_half_up(value: float) -> int:
    return int(value + 0.5)


# 기록의 증상 강도 평균 (강도 정보가 없으면 None)
def _average_intensity(record, symptom_types: list[str]) -> float | None:
    intensities = load_intensities(record.preg_record_survey_answers)
    values = [intensities[t] for t in symptom_types if t in intensities]
    return round(sum(values) / len(values), 1) if values else None


# 한국 시간 기준 하루 [00:00, 다음날 00:00)
def _day_bounds(day: date) -> tuple[datetime, datetime]:
    start = datetime.combine(day, time.min, KST)
    return start, start + timedelta(days=1)


# 증상 기록 서비스: 산모가 오늘의 증상을 작성/수정하고 열람한다.
class SymptomService:
    def __init__(self, repo: SymptomRepository):
        self.repo = repo

    # 본인 소유의 임신 정보가 아니면 존재 여부를 노출하지 않고 404 처리
    async def _get_owned_pregnancy(self, user_id: int, pregnancy_id: int):
        pregnancy = await self.repo.find_owned_pregnancy(pregnancy_id, user_id)
        if pregnancy is None:
            raise HTTPException(status_code=404, detail="임신 정보를 찾을 수 없습니다.")
        return pregnancy

    # 조회는 승인된 보호자에게도 허용
    async def _get_readable_pregnancy(self, user_id: int, pregnancy_id: int):
        pregnancy = await self.repo.find_readable_pregnancy(pregnancy_id, user_id)
        if pregnancy is None:
            raise HTTPException(status_code=404, detail="임신 정보를 찾을 수 없습니다.")
        return pregnancy

    # 종료된 임신은 조회만 가능
    @staticmethod
    def _is_writable(pregnancy) -> bool:
        return pregnancy.pregnancy_status == "PREBIRTH" and pregnancy.pregnancy_ended_on is None

    # 기록 + 증상 종류 + 강도(설문 응답)를 응답 DTO로 변환
    @staticmethod
    def _to_response(record, symptom_types: list[str]) -> SymptomRecordResponseDTO:
        intensities = load_intensities(record.preg_record_survey_answers)
        return SymptomRecordResponseDTO(
            id=record.id,
            record_date=record.preg_record_date.astimezone(KST).date(),
            condition=record.preg_record_condition,
            symptoms=[SymptomItemDTO(type=t, intensity=intensities.get(t)) for t in symptom_types],
            memo=record.preg_record_memo,
        )

    # 1. 증상 기록 페이지 조회 (오늘 기록 + 최근 기록)
    async def get_today(self, user_id: int, pregnancy_id: int) -> SymptomTodayResponseDTO:
        pregnancy = await self._get_readable_pregnancy(user_id, pregnancy_id)
        today = datetime.now(KST).date()
        start, end = _day_bounds(today)
        today_record = await self.repo.find_record_between(pregnancy_id, start, end)
        recents = await self.repo.find_recent_records_before(pregnancy_id, start, RECENT_LIMIT)
        ids = [r.id for r in recents] + ([today_record.id] if today_record else [])
        types = await self.repo.find_symptom_types(ids)
        return SymptomTodayResponseDTO(
            today=today,
            record=self._to_response(today_record, types.get(today_record.id, [])) if today_record else None,
            recent_records=[self._to_response(r, types.get(r.id, [])) for r in recents],
            writable=self._is_writable(pregnancy) and pregnancy.user_id == user_id,
        )

    # 2. 증상 기록 저장 (하루 한 건)
    #    - record_date 가 없거나 오늘이면: 오늘 기록이 있으면 수정, 없으면 새로 등록
    #    - record_date 가 지난 날짜면: 그날 이미 있는 기록만 수정 (지난 날짜의 기록을 새로 만들지는 않는다)
    async def save_today(self, user_id: int, pregnancy_id: int, dto: SymptomTodaySaveDTO) -> SymptomRecordResponseDTO:
        pregnancy = await self._get_owned_pregnancy(user_id, pregnancy_id)
        if not self._is_writable(pregnancy):
            raise HTTPException(status_code=409, detail="종료된 임신의 증상 기록은 수정할 수 없습니다.")
        now = datetime.now(KST)
        today = now.date()
        target_day = dto.record_date or today
        if target_day > today:
            raise HTTPException(status_code=400, detail="미래 날짜의 증상은 기록할 수 없습니다.")
        start, end = _day_bounds(target_day)
        values = dict(
            preg_record_memo=dto.memo,
            preg_record_condition=dto.condition.value,
            preg_record_survey_version=SURVEY_VERSION,
            preg_record_survey_answers=dump_survey_answers(dto.intensities),
        )
        record = await self.repo.find_record_between(pregnancy_id, start, end)
        if record is None:
            if target_day != today:
                raise HTTPException(status_code=404, detail="해당 날짜의 증상 기록을 찾을 수 없습니다.")
            record = await self.repo.add_record(pregnancy_id=pregnancy_id, preg_record_date=now, **values)
        else:
            record = await self.repo.update_record(record, **values)
        symptom_types = [s.value for s in dto.symptoms]
        await self.repo.replace_symptoms(record.id, symptom_types)
        await self.repo.save()
        return self._to_response(record, symptom_types)

    # 3. 증상 목록 조회 (최신순, 기간·증상 필터, 페이지 단위로 이어 불러오기)
    async def list_records(self, user_id: int, pregnancy_id: int, period_days: int | None,
                           symptom_filter: list[str], offset: int, limit: int) -> SymptomListResponseDTO:
        await self._get_readable_pregnancy(user_id, pregnancy_id)
        start = None
        if period_days is not None:
            # "최근 N일" = 오늘을 포함한 N일
            start = _day_bounds(datetime.now(KST).date())[0] - timedelta(days=period_days - 1)
        total = await self.repo.count_records(pregnancy_id, start, symptom_filter)
        records = await self.repo.find_records_page(pregnancy_id, start, symptom_filter, offset, limit)
        types = await self.repo.find_symptom_types([r.id for r in records])
        items = []
        for record in records:
            record_types = types.get(record.id, [])
            response = self._to_response(record, record_types)
            items.append(SymptomListItemDTO(
                id=response.id, record_date=response.record_date, condition=response.condition,
                symptoms=response.symptoms, memo=response.memo,
                average_intensity=_average_intensity(record, record_types),
            ))
        return SymptomListResponseDTO(
            items=items, total_count=total, offset=offset, limit=limit, has_more=offset + len(items) < total,
        )

    # 4. 월 증상 요약 (기록한 날, 평균 컨디션, 평균 강도, 자주 나타난 증상, 컨디션 분포)
    async def get_summary(self, user_id: int, pregnancy_id: int, year: int | None, month: int | None) -> SymptomSummaryResponseDTO:
        await self._get_readable_pregnancy(user_id, pregnancy_id)
        today = datetime.now(KST).date()
        year, month = year or today.year, month or today.month
        start = datetime(year, month, 1, tzinfo=KST)
        end = datetime(year + 1, 1, 1, tzinfo=KST) if month == 12 else datetime(year, month + 1, 1, tzinfo=KST)
        records = await self.repo.find_records_between(pregnancy_id, start, end)
        types = await self.repo.find_symptom_types([r.id for r in records])

        distribution = {name: 0 for name in CONDITION_ORDER}
        counts: dict[str, int] = {}
        intensity_values: list[int] = []
        for record in records:
            distribution[record.preg_record_condition] = distribution.get(record.preg_record_condition, 0) + 1
            intensities = load_intensities(record.preg_record_survey_answers)
            for symptom_type in types.get(record.id, []):
                counts[symptom_type] = counts.get(symptom_type, 0) + 1
                if symptom_type in intensities:
                    intensity_values.append(intensities[symptom_type])

        average_condition = None
        if records:
            levels = [CONDITION_ORDER.index(r.preg_record_condition) for r in records if r.preg_record_condition in CONDITION_ORDER]
            if levels:
                average_condition = CONDITION_ORDER[min(len(CONDITION_ORDER) - 1, _round_half_up(sum(levels) / len(levels)))]
        top = sorted(counts.items(), key=lambda item: (-item[1], item[0]))[:TOP_SYMPTOM_LIMIT]
        return SymptomSummaryResponseDTO(
            year=year, month=month, recorded_days=len(records),
            average_condition=average_condition,
            average_intensity=round(sum(intensity_values) / len(intensity_values), 1) if intensity_values else None,
            top_symptoms=[SymptomTopDTO(type=name, count=count) for name, count in top],
            condition_distribution=distribution,
        )

    # 5. 증상 기록 상세 (기록 + 이번 주 컨디션 + 이전/다음 기록 + 이번 주 반복 증상)
    async def get_detail(self, user_id: int, pregnancy_id: int, record_id: int) -> SymptomDetailResponseDTO:
        pregnancy = await self._get_readable_pregnancy(user_id, pregnancy_id)
        record = await self.repo.find_record(pregnancy_id, record_id)
        if record is None:
            raise HTTPException(status_code=404, detail="증상 기록을 찾을 수 없습니다.")
        day = record.preg_record_date.astimezone(KST).date()
        day_start, day_end = _day_bounds(day)

        week_start = day_start - timedelta(days=WEEK_DAYS - 1)
        week_records = await self.repo.find_records_between(pregnancy_id, week_start, day_end)
        previous = await self.repo.find_neighbor_record(pregnancy_id, day_start, previous=True)
        following = await self.repo.find_neighbor_record(pregnancy_id, day_end, previous=False)
        neighbors = [n for n in (previous, following) if n is not None]
        # 반복 증상 안내("복통이 이번 주 N번")는 열어 본 기록 날짜가 아니라 "오늘 포함 최근 7일"을 공통 기준으로 센다.
        # (7칸 컨디션 줄 week 는 위의 기록 날짜 기준 그대로 둔다.)
        today = datetime.now(KST).date()
        count_start = _day_bounds(today - timedelta(days=WEEK_DAYS - 1))[0]
        count_end = _day_bounds(today)[1]
        count_records = await self.repo.find_records_between(pregnancy_id, count_start, count_end)
        types = await self.repo.find_symptom_types(
            [r.id for r in week_records] + [r.id for r in count_records] + [n.id for n in neighbors])

        by_day = {r.preg_record_date.astimezone(KST).date(): r for r in week_records}
        week = []
        for offset in range(WEEK_DAYS):
            current = day - timedelta(days=WEEK_DAYS - 1 - offset)
            found = by_day.get(current)
            week.append(SymptomWeekDayDTO(
                date=current, record_id=found.id if found else None,
                condition=found.preg_record_condition if found else None,
            ))

        # 이 기록의 증상 중 최근 7일(오늘 포함)에 가장 많이 기록된 증상
        week_counts: dict[str, int] = {}
        for week_record in count_records:
            for symptom_type in types.get(week_record.id, []):
                week_counts[symptom_type] = week_counts.get(symptom_type, 0) + 1
        own_types = types.get(record.id, [])
        top = None
        if own_types:
            best = max(own_types, key=lambda t: week_counts.get(t, 0))
            top = SymptomTopDTO(type=best, count=week_counts.get(best, 0))

        def neighbor(found) -> SymptomNeighborDTO | None:
            if found is None:
                return None
            return SymptomNeighborDTO(
                id=found.id, record_date=found.preg_record_date.astimezone(KST).date(),
                condition=found.preg_record_condition, symptoms=types.get(found.id, []),
            )

        base = self._to_response(record, own_types)
        return SymptomDetailResponseDTO(
            id=base.id, record_date=base.record_date, recorded_at=record.preg_record_date.astimezone(KST),
            condition=base.condition, symptoms=base.symptoms, memo=base.memo,
            writable=self._is_writable(pregnancy) and pregnancy.user_id == user_id, week=week,
            previous=neighbor(previous), next=neighbor(following), week_top_symptom=top,
        )

    # 6. 증상 기록 삭제
    async def delete_record(self, user_id: int, pregnancy_id: int, record_id: int) -> None:
        pregnancy = await self._get_owned_pregnancy(user_id, pregnancy_id)
        if not self._is_writable(pregnancy):
            raise HTTPException(status_code=409, detail="종료된 임신의 증상 기록은 삭제할 수 없습니다.")
        record = await self.repo.find_record(pregnancy_id, record_id)
        if record is None:
            raise HTTPException(status_code=404, detail="증상 기록을 찾을 수 없습니다.")
        await self.repo.delete_record(record)
        await self.repo.save()


def get_symptom_service(repo: SymptomRepository = Depends(get_symptom_repository)):
    return SymptomService(repo)

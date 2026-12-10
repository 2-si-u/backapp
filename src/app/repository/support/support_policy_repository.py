from datetime import date, datetime, timedelta

from fastapi import Depends
from sqlalchemy import case, func, or_, select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.enum.support.support_enum import ApplyPeriodTypeEnum, SupportCategoryEnum, SupportSearchScopeEnum, SupportSortEnum, SupportStatusEnum
from app.infrastructure.postgresql import get_postgresql_db
from app.model.support.support_policy_model import SupportPolicy
from app.model.support.support_sync_model import SupportSyncRun
from app.schema.support.support_policy_schema import SupportPolicyDTO
from app.util.support.support_policy_util import KST, UNKNOWN_PERIOD_MAX_AGE

CHUNK_SIZE = 500  # 한 번의 SQL에 넣는 최대 행 수
# 제목에 이 단어가 있으면 '의료비' 정책으로 본다. (카테고리와 겹칠 수 있다)
MEDICAL_WORDS = ("의료비", "진료비", "검사비", "시술비", "치료비")
# 값이 달라졌는지 비교할 컬럼 (중복 판단 기준인 source, external_id 는 제외)
COMPARE_COLUMNS = [name for name in SupportPolicyDTO.model_fields if name not in ("source", "external_id")] + ["status"]
# 검색 범위별로 찾을 칸
SEARCH_COLUMNS = {
    SupportSearchScopeEnum.ALL: (SupportPolicy.title, SupportPolicy.summary, SupportPolicy.target, SupportPolicy.agency),
    SupportSearchScopeEnum.TITLE: (SupportPolicy.title,),
    SupportSearchScopeEnum.CONTENT: (SupportPolicy.summary, SupportPolicy.target),
    SupportSearchScopeEnum.AGENCY: (SupportPolicy.agency,),
}


# 신규는 등록하고, 이미 있으면 갱신하는 SQL을 만든다. updated_at 은 내용이 바뀐 경우에만 바뀐다.
def build_upsert(rows: list[dict]):
    statement = insert(SupportPolicy).values(rows)
    new = statement.excluded
    changed = or_(*[getattr(SupportPolicy, name).is_distinct_from(new[name]) for name in COMPARE_COLUMNS])
    values = {name: new[name] for name in COMPARE_COLUMNS}
    values["last_synced_at"] = new.last_synced_at
    values["updated_at"] = case((changed, new.updated_at), else_=SupportPolicy.updated_at)
    return statement.on_conflict_do_update(
        index_elements=[SupportPolicy.source, SupportPolicy.external_id], set_=values,
    ).returning(SupportPolicy.created_at, SupportPolicy.updated_at)


# 사용자에게 보여줄 수 있는 정책의 조건. 수집한 뒤 시간이 지나 마감된 것도 걸러낸다.
def visible_conditions(today: date) -> list:
    oldest = datetime.combine(today - UNKNOWN_PERIOD_MAX_AGE, datetime.min.time(), KST)
    return [
        SupportPolicy.status == SupportStatusEnum.ACTIVE,
        or_(SupportPolicy.apply_end_date.is_(None), SupportPolicy.apply_end_date >= today),
        or_(SupportPolicy.apply_period_type != ApplyPeriodTypeEnum.UNKNOWN, SupportPolicy.source_updated_at >= oldest),
    ]


class SupportPolicyRepository:
    def __init__(self, db: AsyncSession):
        self.db = db

    # 정책 여러 건을 UPSERT 하고 (신규 건수, 수정 건수)를 돌려준다.
    async def upsert(self, policies: list[SupportPolicyDTO], now: datetime) -> tuple[int, int]:
        created = updated = 0
        stamps = {"status": SupportStatusEnum.ACTIVE, "created_at": now, "last_synced_at": now, "updated_at": now}
        for start in range(0, len(policies), CHUNK_SIZE):
            rows = [policy.model_dump() | stamps for policy in policies[start:start + CHUNK_SIZE]]
            for created_at, updated_at in (await self.db.execute(build_upsert(rows))).all():
                if created_at == now:  # 이번에 처음 들어간 행
                    created += 1
                elif updated_at == now:  # 내용이 바뀐 행
                    updated += 1
        return created, updated

    # 해당 출처에서 현재 활성 상태인 정책 수
    async def count_active(self, source: str) -> int:
        return await self.db.scalar(select(func.count(SupportPolicy.id)).where(
            SupportPolicy.source == source, SupportPolicy.status == SupportStatusEnum.ACTIVE))

    # 저장된 정책이 하나라도 있는지 확인한다.
    async def has_policies(self) -> bool:
        return await self.db.scalar(select(SupportPolicy.id).limit(1)) is not None

    # 이번 수집(now)에서 확인되지 않은 활성 정책을 비활성화하고 건수를 돌려준다.
    async def deactivate_missing(self, source: str, now: datetime) -> int:
        result = await self.db.execute(update(SupportPolicy).where(
            SupportPolicy.source == source, SupportPolicy.status == SupportStatusEnum.ACTIVE,
            SupportPolicy.last_synced_at < now,
        ).values(status=SupportStatusEnum.INACTIVE, updated_at=now))
        return result.rowcount

    # 사용자 목록: (전체 개수, 정책 목록)
    async def find_policies(
        self, category: SupportCategoryEnum | None, region: str | None, keyword: str | None,
        sort: SupportSortEnum, offset: int, limit: int, today: date, medical: bool = False,
        fields: list[str] | None = None, scope: SupportSearchScopeEnum = SupportSearchScopeEnum.ALL,
    ):
        conditions = visible_conditions(today)
        if category:
            conditions.append(SupportPolicy.category == category)
        if fields:  # 서비스분야 중 하나라도 맞으면 보여준다.
            conditions.append(SupportPolicy.service_field.in_(fields))
        if medical:
            conditions.append(or_(*[SupportPolicy.title.contains(word) for word in MEDICAL_WORDS]))
        if region:  # 원본에 지역 필드가 없어 담당 기관명("서울특별시 강서구")으로 찾는다.
            conditions.append(SupportPolicy.agency.icontains(region, autoescape=True))
        if keyword:  # 입력의 %, _ 는 글자로 취급한다.
            columns = SEARCH_COLUMNS[scope]
            conditions.append(or_(*[column.icontains(keyword, autoescape=True) for column in columns]))

        # 최신순: 새로 등록된 정책이 맨 앞에 오고, 등록일이 같으면 최근 수정 순
        latest = [SupportPolicy.source_created_at.desc().nulls_last(),
                  SupportPolicy.source_updated_at.desc().nulls_last(), SupportPolicy.id.desc()]
        # 마감 임박순: 마감일이 가까운 것부터, 마감일이 없는 것은 뒤에 최신순으로
        order_by = [SupportPolicy.apply_end_date.asc().nulls_last(), *latest] if sort == SupportSortEnum.DEADLINE else latest
        total = await self.db.scalar(select(func.count(SupportPolicy.id)).where(*conditions))
        rows = await self.db.scalars(select(SupportPolicy).where(*conditions).order_by(*order_by).offset(offset).limit(limit))
        return total, list(rows.all())

    # 사용자 상세: 보여줄 수 없는 정책이면 None
    async def find_policy(self, policy_id: int, today: date) -> SupportPolicy | None:
        return await self.db.scalar(select(SupportPolicy).where(SupportPolicy.id == policy_id, *visible_conditions(today)))

    # 가장 최근에 끝난 수집 기록
    async def find_last_run(self) -> SupportSyncRun | None:
        return await self.db.scalar(select(SupportSyncRun).order_by(SupportSyncRun.id.desc()).limit(1))

    # 활성 정책 수와, 정책 내용이 마지막으로 바뀐 시각
    async def summarize(self) -> tuple[int, datetime | None]:
        active = func.count(SupportPolicy.id).filter(SupportPolicy.status == SupportStatusEnum.ACTIVE)
        return (await self.db.execute(select(active, func.max(SupportPolicy.updated_at)))).one()

    # 수집 기록 1건 추가
    def add_run(self, run: SupportSyncRun):
        self.db.add(run)

    # 지금까지의 변경을 확정
    async def commit(self):
        await self.db.commit()


# 의존성 주입용
def get_support_policy_repository(db: AsyncSession = Depends(get_postgresql_db)):
    return SupportPolicyRepository(db)

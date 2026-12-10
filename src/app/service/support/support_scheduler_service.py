"""매일 정해진 시각(한국 시간)에 지원 정책을 수집합니다. 추가 설치 없이 asyncio 만 씁니다."""
import asyncio
import logging
import os
from contextlib import asynccontextmanager, suppress
from datetime import datetime, time, timedelta

from app.service.support.support_sync_service import SupportSyncRunningError, run_support_sync
from app.util.support.support_policy_util import KST

DEFAULT_TIME = time(9, 0)
CHECK_SECONDS = 60  # 노트북이 잠들었다 깨어나도 늦지 않게, 길게 자지 않고 시계를 다시 확인한다.

logger = logging.getLogger("uvicorn.error")  # uvicorn 터미널에 그대로 보이는 로거


# "09:00" 형식의 설정값을 시각으로 바꾼다. 잘못된 값이면 오전 9시를 쓴다.
def parse_run_time(value: str) -> time:
    if not value.strip():
        return DEFAULT_TIME
    try:
        return datetime.strptime(value.strip(), "%H:%M").time()
    except ValueError:
        logger.warning("SUPPORT_SCHEDULE_TIME 형식이 잘못되어 09:00 을 사용합니다. (예: 09:00)")
        return DEFAULT_TIME


# 다음 실행 시각. 오늘 시각이 이미 지났으면 내일이다.
def next_run_at(now: datetime, run_time: time) -> datetime:
    target = datetime.combine(now.date(), run_time, KST)
    return target if target > now else target + timedelta(days=1)


# 수집을 1번 시도하고 결과를 로그로 남긴다. 어떤 실패도 서버에는 영향을 주지 않는다.
async def collect(label: str, needed) -> None:
    try:
        result = await run_support_sync(needed)
    except SupportSyncRunningError:
        logger.info("[지원 정책] %s 건너뜀: 다른 곳에서 수집 중", label)
    except Exception as error:  # 오류 내용에 인증키가 섞일 수 있어 종류만 남긴다.
        logger.error("[지원 정책] %s 실패: %s", label, type(error).__name__)
    else:
        if result is None:
            logger.info("[지원 정책] %s 건너뜀: 이미 수집되어 있음", label)
            return
        logger.info("[지원 정책] %s %s: 관련 %d, 신규 %d, 수정 %d, 비활성화 %d, 실패 %d",
                    label, result.status.value, result.matched_count, result.created_count,
                    result.updated_count, result.deactivated_count, result.failed_count)


# 데이터가 비어 있으면 먼저 1번 수집하고, 이후 매일 정해진 시각에 수집한다.
async def scheduler_loop(run_time: time) -> None:
    async def is_empty(repo):
        return not await repo.has_policies()

    await collect("최초 수집", is_empty)
    while True:
        target = next_run_at(datetime.now(KST), run_time)
        logger.info("[지원 정책] 다음 자동 수집: %s (한국 시간)", target.strftime("%Y-%m-%d %H:%M"))
        while (remaining := (target - datetime.now(KST)).total_seconds()) > 0:
            await asyncio.sleep(min(remaining, CHECK_SECONDS))

        # 워커가 여러 개여도 한 번만: 이 시각 이후 수집 기록이 있으면 다른 워커가 이미 한 것이다.
        async def not_run_yet(repo, since=target):
            last = await repo.find_last_run()
            return last is None or last.started_at < since

        await collect("자동 수집", not_run_yet)


# 서버 시작 때 스케줄러를 켜고, 종료 때 끈다. SUPPORT_SCHEDULER_ENABLED=true 일 때만 동작한다.
@asynccontextmanager
async def run_support_scheduler():
    if os.getenv("SUPPORT_SCHEDULER_ENABLED", "").strip().lower() != "true":
        yield
        return
    task = asyncio.create_task(scheduler_loop(parse_run_time(os.getenv("SUPPORT_SCHEDULE_TIME", ""))))
    try:
        yield
    finally:
        task.cancel()
        with suppress(asyncio.CancelledError):
            await task

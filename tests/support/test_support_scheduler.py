import os
import unittest
from datetime import datetime, time
from unittest.mock import AsyncMock, MagicMock, patch

os.environ.setdefault("POSTGRESQL_DATABASE_URL", "postgresql+asyncpg://test:test@localhost/test")

from app.service.support import support_scheduler_service as scheduler
from app.service.support import support_sync_service as sync_service
from app.util.support.support_policy_util import KST


# 잠금을 잡은 것으로 흉내 내는 컨텍스트
def fake_context(value):
    context = MagicMock()
    context.__aenter__ = AsyncMock(return_value=value)
    context.__aexit__ = AsyncMock(return_value=False)
    return context


class SupportSchedulerTest(unittest.IsolatedAsyncioTestCase):
    # 설정값 해석: 정상, 빈 값, 잘못된 값
    def test_parse_run_time(self):
        self.assertEqual(scheduler.parse_run_time("14:05"), time(14, 5))
        self.assertEqual(scheduler.parse_run_time(""), time(9, 0))
        self.assertEqual(scheduler.parse_run_time("25:00"), time(9, 0))

    # 시각 전이면 오늘, 지났거나 같으면 내일
    def test_next_run_at(self):
        run_time = time(9, 0)
        self.assertEqual(scheduler.next_run_at(datetime(2026, 12, 8, 8, 59, tzinfo=KST), run_time), datetime(2026, 12, 8, 9, 0, tzinfo=KST))
        self.assertEqual(scheduler.next_run_at(datetime(2026, 12, 8, 9, 0, tzinfo=KST), run_time), datetime(2026, 12, 9, 9, 0, tzinfo=KST))
        self.assertEqual(scheduler.next_run_at(datetime(2026, 12, 31, 10, 0, tzinfo=KST), run_time), datetime(2027, 1, 1, 9, 0, tzinfo=KST))

    # 설정을 켜지 않으면 아무것도 실행하지 않는다.
    async def test_disabled_by_default(self):
        with patch.dict(os.environ, {"SUPPORT_SCHEDULER_ENABLED": ""}), patch.object(scheduler, "scheduler_loop") as loop:
            async with scheduler.run_support_scheduler():
                pass
        loop.assert_not_called()

    # 필요 없다고 판단하면 잠금만 잡고 수집하지 않는다.
    async def test_skips_when_not_needed(self):
        with patch.dict(os.environ, {"SUPPORT_GOV24_API_KEY": "test"}), \
                patch.object(sync_service, "support_sync_lock", return_value=fake_context(True)), \
                patch.object(sync_service, "AsyncSessionLocal", return_value=fake_context(MagicMock())), \
                patch.object(sync_service.SupportSyncService, "sync", new=AsyncMock()) as sync:
            self.assertIsNone(await sync_service.run_support_sync(AsyncMock(return_value=False)))
        sync.assert_not_awaited()

    # 수집이 실패해도 예외가 밖으로 나가지 않고, 오류 내용은 로그에 남기지 않는다.
    async def test_failure_is_contained(self):
        with patch.object(scheduler, "run_support_sync", new=AsyncMock(side_effect=RuntimeError("serviceKey=secret"))), \
                self.assertLogs("uvicorn.error", level="ERROR") as logs:
            await scheduler.collect("자동 수집", None)
        self.assertNotIn("secret", "".join(logs.output))


if __name__ == "__main__":
    unittest.main()

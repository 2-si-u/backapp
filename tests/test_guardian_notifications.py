import unittest
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock, patch

from fastapi import HTTPException

from app.api.my_page_api import GuardianDecision, GuardianRequest, decide_guardian, request_guardian
from app.model.user_notification_model import UserNotification
from app.service.user_notification_service import deliver_notification_push


class GuardianNotificationTests(unittest.IsolatedAsyncioTestCase):
    async def test_request_notifies_owner_after_commit_and_duplicate_is_rejected(self):
        added = []
        background = Mock()

        async def commit():
            background.add_task.assert_not_called()
            added[-1].id = 80

        db = SimpleNamespace(
            scalars=AsyncMock(side_effect=[
                SimpleNamespace(all=lambda: [7]), SimpleNamespace(all=lambda: [SimpleNamespace(id=20)]),
                SimpleNamespace(all=lambda: [7]), SimpleNamespace(all=lambda: [SimpleNamespace(id=20)]),
            ]),
            scalar=AsyncMock(side_effect=[None, 10]),
            add=added.append,
            commit=AsyncMock(side_effect=commit),
        )
        request = SimpleNamespace(headers={"authorization": "Bearer test"})
        await request_guardian(GuardianRequest(code="CODE"), request, background, SimpleNamespace(id=8), db)
        notice, = (row for row in added if isinstance(row, UserNotification))
        self.assertEqual((notice.user_id, notice.notification_type, notice.link),
                         (7, "GUARDIAN_REQUESTED", "/my#guardian-requests"))
        with self.assertRaises(HTTPException) as error:
            await request_guardian(GuardianRequest(code="CODE"), request, background, SimpleNamespace(id=8), db)
        self.assertEqual(error.exception.status_code, 409)
        background.add_task.assert_called_once_with(deliver_notification_push, 7, 80, notice.title)

    async def test_only_accept_notifies_the_guardian(self):
        for action in ("accept", "reject", "remove"):
            with self.subTest(action=action):
                added = []
                background = Mock()

                async def commit():
                    background.add_task.assert_not_called()
                    for notice in added:
                        notice.id = 81

                link = SimpleNamespace(user_id=8, relationship_status=(action == "remove"))
                db = SimpleNamespace(scalar=AsyncMock(return_value=link), add=added.append,
                                     commit=AsyncMock(side_effect=commit))
                request = SimpleNamespace(headers={"authorization": "Bearer test"})
                await decide_guardian(1, GuardianDecision(action=action), request, background, SimpleNamespace(id=7), db)
                if action == "accept":
                    notice, = added
                    self.assertEqual((notice.user_id, notice.notification_type, notice.link),
                                     (8, "GUARDIAN_APPROVED", "/my#linked-mothers"))
                    background.add_task.assert_called_once_with(deliver_notification_push, 8, 81, notice.title)
                else:
                    self.assertEqual(added, [])
                    background.add_task.assert_not_called()

    async def test_push_uses_same_saved_notification_id(self):
        with patch("app.service.user_notification_service.send_user_push", new_callable=AsyncMock) as send:
            await deliver_notification_push(7, 80, "새 알림")
        send.assert_awaited_once_with(7, "새 알림", {"notificationId": 80})

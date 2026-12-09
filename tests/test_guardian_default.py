"""보호자의 기본 산모 저장: 승인된 내 연결만 고를 수 있고 하나만 남습니다. 실회원 데이터는 쓰지 않습니다."""
import unittest
from types import SimpleNamespace

from fastapi import HTTPException
from sqlalchemy import create_engine, text
from sqlalchemy.orm import Session

from app.api.my_page_api import set_default_linked
from app.model.relationship_model import Relationship

GUARDIAN = 2


class AsyncSessionAdapter:
    """메모리 DB의 동기 세션을 API가 쓰는 await 방식으로 감쌉니다."""

    def __init__(self, session):
        self.session = session

    async def scalar(self, statement):
        return self.session.scalar(statement)

    async def execute(self, statement):
        return self.session.execute(statement)

    async def commit(self):
        self.session.commit()


class DefaultLinkedMotherTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        engine = create_engine("sqlite://")
        self.addCleanup(engine.dispose)
        with engine.begin() as connection:
            connection.execute(text("CREATE TABLE users (id INTEGER, user_status BOOLEAN, user_deleted_at TIMESTAMP)"))
            connection.execute(text("CREATE TABLE pregnancies (id INTEGER, user_id INTEGER)"))
            connection.execute(text("INSERT INTO users VALUES (1, 1, NULL), (2, 1, NULL), (3, 1, NULL)"))
            connection.execute(text("INSERT INTO pregnancies VALUES (11, 1), (12, 3)"))
            # 모델의 고유 인덱스까지 함께 만들어집니다.
            Relationship.__table__.create(connection)
        self.session = Session(engine)
        self.addCleanup(self.session.close)
        # 1·2번은 승인된 내 연결, 3번은 승인 대기, 4번은 다른 보호자의 연결입니다.
        for link_id, pregnancy_id, user_id, approved in ((1, 11, 2, True), (2, 12, 2, True), (3, 11, 2, False), (4, 11, 3, True)):
            self.session.add(Relationship(id=link_id, pregnancy_id=pregnancy_id, user_id=user_id,
                                          relationship_status=approved, relationship_access_scope="SUMMARY"))
        self.session.commit()

    async def choose(self, link_id):
        request = SimpleNamespace(headers={"authorization": "Bearer test"})
        await set_default_linked(link_id, request, SimpleNamespace(id=GUARDIAN), AsyncSessionAdapter(self.session))

    def defaults(self):
        rows = self.session.execute(text("SELECT id FROM relationship WHERE relationship_is_default ORDER BY id"))
        return [row.id for row in rows]

    async def test_only_the_latest_choice_stays_default(self):
        for link_id in (1, 2, 2, 1):
            await self.choose(link_id)
            self.assertEqual(self.defaults(), [link_id])

    async def test_pending_or_other_guardians_link_is_rejected(self):
        await self.choose(1)
        for link_id in (3, 4, 99):
            with self.assertRaises(HTTPException) as error:
                await self.choose(link_id)
            self.assertEqual(error.exception.status_code, 404)
        self.assertEqual(self.defaults(), [1])

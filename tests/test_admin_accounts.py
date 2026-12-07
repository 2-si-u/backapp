import os
import sys
import unittest
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy.exc import IntegrityError

sys.path.insert(0, os.path.dirname(__file__))
from app.api import admin_api
from app.infrastructure.postgresql import Base, get_postgresql_db
from app.model.admin_account_model import AdminAccount
from app.service.admin_auth_service import AdminAuthService, admin_key, get_admin_auth_service, password_hash, verify_password
from test_doctor_auth import MemoryRedis

ORIGIN = "http://localhost:3002"
VALID = dict(username="review.kim", name="김검토", password="long-enough-pass", role="REVIEWER")


class FakeDB:
    def __init__(self, account=None, fail=False):
        self.added, self.account, self.fail = [], account, fail
        self.commit = AsyncMock(side_effect=IntegrityError("x", {}, Exception()) if fail else None)
        self.rollback = AsyncMock()

    def add(self, row):
        row.created_at = row.created_at or __import__("datetime").datetime.now()
        row.is_active = True
        self.added.append(row)

    async def scalar(self, query):
        # is_super 는 role 컬럼만 조회하고, login 은 행 전체를 조회합니다.
        if self.account and str(query).startswith("SELECT admin_accounts.role"):
            return self.account.role
        return self.account

    async def scalars(self, query):
        return SimpleNamespace(all=lambda: self.added)


def client_for(db, super_user="admin"):
    app = FastAPI()
    app.include_router(admin_api.router, prefix="/admin")
    redis = MemoryRedis()
    auth = AdminAuthService(redis, db)
    app.dependency_overrides[get_admin_auth_service] = lambda: auth
    app.dependency_overrides[get_postgresql_db] = lambda: db
    return app, redis


class AdminAccountTests(unittest.TestCase):
    def setUp(self):
        self.env = patch.dict(os.environ, {"ADMIN_USERNAME": "admin", "ADMIN_FRONTEND_URL": ORIGIN})
        self.env.start()

    def tearDown(self):
        self.env.stop()

    def login_as(self, client, redis, user):
        import asyncio
        asyncio.run(redis.set(admin_key("tok"), user, ex=3600))
        client.cookies.set("nestep_admin_session", "tok")

    def test_table_is_registered(self):
        self.assertIn("admin_accounts", Base.metadata.tables)
        cols = Base.metadata.tables["admin_accounts"].c
        self.assertTrue(cols.username.unique)
        self.assertFalse(cols.password_hash.nullable)

    def test_create_requires_login_origin_and_super(self):
        db = FakeDB()
        app, redis = client_for(db)
        with TestClient(app) as c:
            self.assertEqual(c.post("/admin/admins", json=VALID, headers={"origin": ORIGIN}).status_code, 401)
            self.login_as(c, redis, "admin")
            self.assertEqual(c.post("/admin/admins", json=VALID).status_code, 403)  # origin 없음
            self.login_as(c, redis, "someone")
            self.assertEqual(c.post("/admin/admins", json=VALID, headers={"origin": ORIGIN}).status_code, 403)  # SUPER 아님
        self.assertEqual(db.added, [])

    def test_super_creates_account_with_hashed_password(self):
        db = FakeDB()
        app, redis = client_for(db)
        with TestClient(app) as c:
            self.login_as(c, redis, "admin")
            r = c.post("/admin/admins", json=VALID, headers={"origin": ORIGIN})
            self.assertEqual(r.status_code, 200, r.text)
            data = r.json()["data"]
            self.assertEqual((data["username"], data["role"]), ("review.kim", "REVIEWER"))
            self.assertNotIn("password", str(data))
            row = db.added[0]
            self.assertNotEqual(row.password_hash, VALID["password"])
            self.assertTrue(verify_password(VALID["password"], row.password_hash))
            self.assertEqual(row.created_by, "admin")
            self.assertEqual(len(c.get("/admin/admins").json()["data"]["items"]), 1)

    def test_validation_and_duplicates(self):
        app, redis = client_for(FakeDB())
        with TestClient(app) as c:
            self.login_as(c, redis, "admin")
            h = {"origin": ORIGIN}
            for bad in [{"password": "short"}, {"username": "Bad Name"}, {"role": "ROOT"}, {"is_active": True}]:
                self.assertEqual(c.post("/admin/admins", json=VALID | bad, headers=h).status_code, 422)
            self.assertEqual(c.post("/admin/admins", json=VALID | {"username": "admin"}, headers=h).status_code, 409)
        app, redis = client_for(FakeDB(fail=True))
        with TestClient(app) as c:
            self.login_as(c, redis, "admin")
            self.assertEqual(c.post("/admin/admins", json=VALID, headers={"origin": ORIGIN}).status_code, 409)

    def test_db_super_can_create_and_db_account_can_login(self):
        import asyncio
        acct = AdminAccount(username="review.kim", name="김", role="SUPER", password_hash=password_hash("long-enough-pass"), created_by="admin")
        db = FakeDB(account=acct)
        redis = MemoryRedis()
        counts = {}
        async def incr(k):
            counts[k] = counts.get(k, 0) + 1
            return counts[k]
        redis.redis_client = SimpleNamespace(incr=incr, expire=AsyncMock())
        service = AdminAuthService(redis, db)
        self.assertTrue(asyncio.run(service.is_super("review.kim")))
        token = asyncio.run(service.login("review.kim", "long-enough-pass", "1.1.1.1"))
        self.assertEqual(asyncio.run(service.current(token)), "review.kim")
        with self.assertRaises(Exception):
            asyncio.run(service.login("review.kim", "wrong-password!", "1.1.1.2"))


if __name__ == "__main__":
    unittest.main()

"""새 가입 병원 ID는 지도 병원 ID와 섞지 않으며 제출 시 다시 검증합니다."""
import unittest
from types import SimpleNamespace
from unittest.mock import AsyncMock
from fastapi import FastAPI, HTTPException
from fastapi.testclient import TestClient
from pydantic import ValidationError
from app.api.doctor_auth_api import router
from app.infrastructure.postgresql import get_postgresql_db
from app.model.hospital_directory_model import HospitalDirectory
from app.schema.doctor_auth_schema import DoctorSocialIdentityDTO
from app.schema.doctor_verification_schema import DoctorApplicationDTO
from app.service.doctor_auth_service import get_doctor_auth_service
from app.service.doctor_verification_service import DoctorVerificationService


def application(**changes):
    return DoctorApplicationDTO(**(dict(doctor_name="검사 의사", doctor_email="test@example.invalid",
        doctor_phone="01000000000", hospital_directory_id=77, doctor_license_number="TEST",
        confirmed_information=True, confirmed_evidence=True) | changes))


class DirectorySubmissionTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.identity = DoctorSocialIdentityDTO(doctor_provider="NAVER", doctor_provider_id="test", doctor_email="test@example.invalid")
        self.storage = SimpleNamespace(upload=AsyncMock(return_value="test-key"), delete=AsyncMock())

    def test_legacy_map_hospital_id_is_not_accepted(self):
        values = application().model_dump()
        values["hospital_id"] = values.pop("hospital_directory_id")
        with self.assertRaises(ValidationError):
            DoctorApplicationDTO(**values)

    async def test_missing_and_inactive_directory_entries_are_rejected_before_upload(self):
        for hospital in [None, SimpleNamespace(id=77, hospital_name="비활성 병원", is_active=False)]:
            db = SimpleNamespace(get=AsyncMock(return_value=hospital))
            with self.assertRaises(HTTPException) as raised:
                await DoctorVerificationService(db, self.storage).submit(self.identity, application(), None)
            self.assertEqual(raised.exception.status_code, 422)
            self.assertEqual(db.get.call_args.args[:2], (HospitalDirectory, 77))
        self.storage.upload.assert_not_awaited()

    async def test_new_doctor_uses_directory_fk_and_database_hospital_name(self):
        added = []
        db = SimpleNamespace(get=AsyncMock(return_value=SimpleNamespace(id=77, hospital_name="DB 원본 병원", is_active=True)),
            add=added.append, flush=AsyncMock(), commit=AsyncMock(), rollback=AsyncMock())
        doctor = await DoctorVerificationService(db, self.storage).submit(self.identity, application(), None)
        self.assertEqual(doctor.hospital_directory_id, 77)
        self.assertEqual(doctor.doctor_hospital, "DB 원본 병원")
        self.assertEqual(doctor.hospital_id, 77)
        self.assertEqual(doctor.doctor_review_status, "PENDING")
        self.assertFalse(doctor.doctor_verification_status)


class DirectorySearchTests(unittest.TestCase):
    def setUp(self):
        self.auth = SimpleNamespace(pending=AsyncMock(return_value=DoctorSocialIdentityDTO(
            doctor_provider="NAVER", doctor_provider_id="test", doctor_email=None)),
            session=AsyncMock(side_effect=HTTPException(401)))
        self.db = SimpleNamespace(execute=AsyncMock(return_value=SimpleNamespace(all=lambda: [SimpleNamespace(
            id=77, hospital_name="DB 원본 병원", hospital_address="서울 주소", department_name="산부인과", obgyn_specialist_count=2)])))
        app = FastAPI()
        app.include_router(router, prefix="/doctors/auth")
        app.dependency_overrides[get_doctor_auth_service] = lambda: self.auth
        app.dependency_overrides[get_postgresql_db] = lambda: self.db
        self.client = TestClient(app)

    def tearDown(self):
        self.client.close()

    def test_anonymous_and_user_session_cannot_list_directory(self):
        self.client.cookies.set("access_token", "general-user-session")
        self.assertEqual(self.client.get("/doctors/auth/hospitals?query=서울").status_code, 401)
        self.db.execute.assert_not_awaited()

    def test_blank_input_does_not_return_default_hospitals(self):
        self.client.cookies.set("doctor_pending_token", "pending-test")
        response = self.client.get("/doctors/auth/hospitals?query=  ")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["data"], [])
        self.db.execute.assert_not_awaited()

    def test_query_uses_active_directory_and_escapes_wildcards(self):
        self.client.cookies.set("doctor_pending_token", "pending-test")
        response = self.client.get("/doctors/auth/hospitals", params={"query": "%_"})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["data"][0]["id"], 77)
        self.assertEqual(response.headers["cache-control"], "no-store")
        statement = self.db.execute.call_args.args[0]
        self.assertIn("hospitals.is_active", str(statement))
        self.assertNotIn("LIMIT", str(statement))
        self.assertIn("%\\%\\_%", statement.compile().params.values())

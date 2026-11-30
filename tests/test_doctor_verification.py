import asyncio
import io
import json
import os
import unittest
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch
from PIL import Image
from fastapi import FastAPI, HTTPException, UploadFile
from fastapi.testclient import TestClient
from pydantic import ValidationError

from app.api import admin_api
from app.api.doctor_auth_api import router as doctor_router
from app.infrastructure.postgresql import get_postgresql_db
from app.schema.doctor_auth_schema import DoctorSocialIdentityDTO
from app.schema.doctor_verification_schema import DoctorApplicationDTO
from app.service.admin_auth_service import AdminAuthService, admin_key, password_hash, verify_password, get_admin_auth_service
from app.service.doctor_auth_service import DoctorAuthService, get_doctor_auth_service, redis_key
from app.service.doctor_license_storage import DoctorLicenseStorage, get_doctor_license_storage, normalize_license
from app.service.doctor_verification_service import DoctorVerificationService
from test_doctor_auth import MemoryRedis


def image_bytes():
    output = io.BytesIO()
    Image.new("RGB", (64, 64), "white").save(output, "PNG")
    return output.getvalue()


def application():
    return dict(doctor_name="테스트 의사", doctor_email="test@example.invalid", doctor_phone="010-0000-0000",
        hospital_directory_id=1, doctor_license_number="TEST-ONLY", confirmed_information=True, confirmed_evidence=True)


class FakeDB:
    def __init__(self):
        self.added = []
        self.rollback = AsyncMock()
        self.commit = AsyncMock()
    async def get(self, model, key, **kwargs):
        return SimpleNamespace(id=1, hospital_name="검사용 병원", is_active=True) if key == 1 else None
    def add(self, row):
        self.added.append(row)
    async def flush(self):
        for row in self.added:
            row.id = 99


class VerificationTests(unittest.TestCase):
    def test_schema_cannot_supply_identity_or_approval(self):
        for extra in [{"doctor_provider_id": "forged"}, {"doctor_verification_status": True}]:
            with self.assertRaises(ValidationError):
                DoctorApplicationDTO(**application(), **extra)

    def test_invalid_confirmations_and_phone_are_rejected(self):
        for fields in [{"confirmed_information": False}, {"confirmed_evidence": False}, {"doctor_phone": "123"}]:
            with self.assertRaises(ValidationError):
                DoctorApplicationDTO(**(application() | fields))

    def test_image_is_verified_and_reencoded(self):
        raw = normalize_license(image_bytes())
        self.assertEqual(Image.open(io.BytesIO(raw)).format, "JPEG")
        for data in [b"", b"<svg>not an image</svg>", b"x" * (5*1024*1024+1)]:
            with self.assertRaises(HTTPException):
                normalize_license(data)

    def test_public_bucket_is_never_uploaded(self):
        s3 = SimpleNamespace(get_public_access_block=AsyncMock(return_value={"PublicAccessBlockConfiguration": {"BlockPublicAcls": False}}), put_object=AsyncMock())
        with patch.dict(os.environ, {"DOCTOR_VERIFICATION_S3_BUCKET": "private-test", "APP_ENV": "dev"}):
            with self.assertRaises(HTTPException) as raised:
                asyncio.run(DoctorLicenseStorage(s3).upload(UploadFile(filename="private-name.png", file=io.BytesIO(image_bytes()))))
        self.assertEqual(raised.exception.status_code, 503)
        s3.put_object.assert_not_awaited()

    def test_private_upload_has_random_key_and_encryption(self):
        s3 = SimpleNamespace(get_public_access_block=AsyncMock(return_value={"PublicAccessBlockConfiguration": dict.fromkeys(["BlockPublicAcls","IgnorePublicAcls","BlockPublicPolicy","RestrictPublicBuckets"],True)}),put_object=AsyncMock())
        with patch.dict(os.environ,{"DOCTOR_VERIFICATION_S3_BUCKET":"private-test","APP_ENV":"dev"}):
            key=asyncio.run(DoctorLicenseStorage(s3).upload(UploadFile(filename="my-license.png",file=io.BytesIO(image_bytes()))))
        self.assertRegex(key,r"^dev/doctor-verifications/[a-f0-9-]{36}/[a-f0-9-]{36}\.jpg$")
        self.assertNotIn("license.png",key)
        self.assertEqual(s3.put_object.call_args.kwargs["ServerSideEncryption"],"AES256")

    def test_db_failure_cleans_uploaded_object(self):
        db=FakeDB();db.commit.side_effect=RuntimeError("DB unavailable")
        storage=SimpleNamespace(upload=AsyncMock(return_value="test-key"),delete=AsyncMock())
        identity=DoctorSocialIdentityDTO(doctor_provider="NAVER",doctor_provider_id="verified-provider-id",doctor_email="test@example.invalid")
        with self.assertRaises(RuntimeError):
            asyncio.run(DoctorVerificationService(db,storage).submit(identity,DoctorApplicationDTO(**application()),None))
        storage.delete.assert_awaited_once_with("test-key")

    def test_review_requires_pending_matching_revision_and_reason(self):
        doctor=SimpleNamespace(id=1,doctor_status=True,doctor_deleted_at=None,doctor_review_status="PENDING",doctor_submission_version=2,doctor_verification_file_key="valid-key")
        db=FakeDB();db.execute=AsyncMock(return_value=SimpleNamespace(scalar_one_or_none=lambda:doctor))
        for decision,version,reason,status in [("APPROVED",1,"",409),("REJECTED",2,"",422)]:
            with self.assertRaises(HTTPException) as raised:
                asyncio.run(DoctorVerificationService(db,None).review(1,decision,version,reason,"admin"))
            self.assertEqual(raised.exception.status_code,status)
        asyncio.run(DoctorVerificationService(db,None).review(1,"APPROVED",2,"","admin"))
        self.assertTrue(doctor.doctor_verification_status)
        self.assertEqual(doctor.doctor_review_status,"APPROVED")
        self.assertEqual(len(db.added),1)
        self.assertEqual(db.added[0].reviewer,"admin")
        with self.assertRaises(HTTPException):
            asyncio.run(DoctorVerificationService(db,None).review(1,"APPROVED",2,"","admin"))

    def test_admin_password_hash(self):
        encoded=password_hash("strong-test-password")
        self.assertTrue(verify_password("strong-test-password",encoded))
        self.assertFalse(verify_password("wrong-password",encoded))
        self.assertFalse(verify_password("anything","invalid"))

    def test_regular_user_and_doctor_cookie_cannot_access_admin(self):
        app=FastAPI();app.include_router(admin_api.router,prefix="/admin")
        redis=MemoryRedis();auth=AdminAuthService(redis)
        app.dependency_overrides[get_admin_auth_service]=lambda:auth
        app.dependency_overrides[get_postgresql_db]=lambda:FakeDB()
        app.dependency_overrides[get_doctor_license_storage]=lambda:SimpleNamespace()
        with TestClient(app) as client:
            client.cookies.set("doctor_session","doctor-token");client.cookies.set("access_token","user-token")
            for path in ["/admin/session","/admin/doctors","/admin/doctors/1","/admin/doctors/1/license-url"]:
                self.assertEqual(client.get(path).status_code,401)
            self.assertEqual(client.post("/admin/doctors/1/review",json={"decision":"APPROVED","submission_version":1}).status_code,401)

    def test_signup_uses_pending_identity_and_never_approves(self):
        redis=MemoryRedis();db=FakeDB()
        async def find(provider,provider_id):
            return db.added[0] if db.added else None
        async def by_id(doctor_id):
            return db.added[0] if db.added else None
        repo=SimpleNamespace(find_by_provider=find,find_by_id=by_id)
        auth=DoctorAuthService(redis,repo)
        identity=DoctorSocialIdentityDTO(doctor_provider="NAVER",doctor_provider_id="real-id",doctor_email="test@example.invalid")
        asyncio.run(redis.set(redis_key("pending","test-pending"),identity.model_dump_json()))
        storage=SimpleNamespace(upload=AsyncMock(return_value="dev/doctor-verifications/test.jpg"),delete=AsyncMock())
        app=FastAPI();app.include_router(doctor_router,prefix="/doctors/auth")
        app.dependency_overrides[get_doctor_auth_service]=lambda:auth
        app.dependency_overrides[get_postgresql_db]=lambda:db
        app.dependency_overrides[get_doctor_license_storage]=lambda:storage
        with patch.dict(os.environ,{"DOCTOR_FRONTEND_URL":"http://localhost:3001","DOCTOR_COOKIE_SECURE":"false"}),TestClient(app) as client:
            client.cookies.set("doctor_pending_token","test-pending")
            files={"file":("test.png",image_bytes(),"image/png")};data={"application":json.dumps(application())}
            self.assertEqual(client.post("/doctors/auth/apply",files=files,data=data,headers={"Origin":"https://untrusted.invalid"}).status_code,403)
            self.assertEqual(len(db.added),0)
            response=client.post("/doctors/auth/apply",files=files,data=data,headers={"Origin":"http://localhost:3001"})
            self.assertEqual(response.status_code,200,response.text)
            self.assertEqual(db.added[0].doctor_provider_id,"real-id")
            self.assertFalse(db.added[0].doctor_verification_status)
            self.assertEqual(db.added[0].doctor_review_status,"PENDING")
            self.assertIsNone(asyncio.run(redis.get(redis_key("pending","test-pending"))))
            self.assertIn("HttpOnly",response.headers["set-cookie"])


if __name__=="__main__":unittest.main()

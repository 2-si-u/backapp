import unittest
from types import SimpleNamespace
from unittest.mock import AsyncMock
from fastapi import HTTPException
from pydantic import ValidationError
from app.schema.doctor_sharing_schema import MaternalSharingUpdate, GuardianSharingUpdate
from app.service.doctor_sharing_service import DoctorSharingService, maternal_flags
from unittest.mock import patch


def link(symptoms=False, guardians=False, version=1):
    return SimpleNamespace(share_symptoms=symptoms, share_guardian_contacts=guardians, sharing_version=version, sharing_updated_at=None)


class SharingTests(unittest.IsolatedAsyncioTestCase):
    def test_flags_require_explicit_boolean_values(self):
        for value in ("false", "true", 1, 0, None):
            with self.assertRaises(ValidationError):
                MaternalSharingUpdate(share_symptoms=value, share_guardian_contacts=False, expected_version=1)

    def test_guardian_boolean_is_strict(self):
        with self.assertRaises(ValidationError): GuardianSharingUpdate(share_contact="true", expected_version=1)

    def test_client_cannot_select_another_owner(self):
        with self.assertRaises(ValidationError): GuardianSharingUpdate(share_contact=True, expected_version=1, user_id=3)

    def test_positive_version_required(self):
        with self.assertRaises(ValidationError): GuardianSharingUpdate(share_contact=True, expected_version=0)

    def test_default_flags_are_private(self):
        self.assertFalse(maternal_flags([link()])["share_symptoms"])
        self.assertFalse(maternal_flags([link()])["share_guardian_contacts"])

    def test_duplicate_link_does_not_broaden_consent(self):
        flags = maternal_flags([link(True, True, 2), link(False, False, 1)])
        self.assertFalse(flags["share_symptoms"])
        self.assertFalse(flags["share_guardian_contacts"])
        self.assertEqual(flags["version"], 2)

    def test_empty_links_never_mean_shared(self):
        with self.assertRaises(HTTPException): maternal_flags([])

    async def test_unshared_does_not_query_contacts_or_records(self):
        db = SimpleNamespace(scalars=AsyncMock(return_value=SimpleNamespace(all=lambda: [link()])), scalar=AsyncMock(), execute=AsyncMock())
        with patch("app.service.doctor_sharing_service.DoctorRecordService") as care:
            care.return_value.require_care = AsyncMock(return_value=SimpleNamespace(user_id=1))
            result = await DoctorSharingService(db).doctor_context(2, 3, 1, 5)
        self.assertIsNone(result["symptoms"]["total"])
        self.assertEqual(result["symptoms"]["items"], [])
        self.assertEqual(result["guardian_contacts"]["items"], [])
        db.scalar.assert_not_called()
        db.execute.assert_not_called()

    async def test_care_authorization_precedes_sharing(self):
        db = SimpleNamespace(scalars=AsyncMock())
        with patch("app.service.doctor_sharing_service.DoctorRecordService") as care:
            care.return_value.require_care = AsyncMock(side_effect=HTTPException(404))
            with self.assertRaises(HTTPException): await DoctorSharingService(db).doctor_context(2, 3, 1, 5)
        db.scalars.assert_not_called()

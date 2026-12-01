import unittest
from types import SimpleNamespace
from unittest.mock import AsyncMock
from fastapi import HTTPException
from pydantic import ValidationError
from app.schema.doctor_sharing_schema import MaternalSharingUpdate, GuardianSharingUpdate
from app.service.doctor_sharing_service import DoctorSharingService, maternal_flags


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

    async def test_context_reads_records_without_sharing_flags_or_care_links(self):
        db = SimpleNamespace(
            scalar=AsyncMock(side_effect=[SimpleNamespace(user_id=1), 0]),
            scalars=AsyncMock(return_value=SimpleNamespace(all=lambda: [])),
            execute=AsyncMock(return_value=SimpleNamespace(all=lambda: [])),
        )
        result = await DoctorSharingService(db).doctor_context(2, 3, 1, 5)
        self.assertEqual(result["symptoms"]["total"], 0)
        self.assertEqual(result["guardian_contacts"]["items"], [])
        sql = str(db.execute.call_args.args[0])
        self.assertNotIn("share_contact_with_doctors", sql)
        self.assertIn("relationship_approved_at IS NOT NULL", sql)
        self.assertNotIn("pregnancy_care_links", str(db.scalar.call_args_list[0].args[0]))

    async def test_unavailable_mother_is_rejected_before_context(self):
        db = SimpleNamespace(scalar=AsyncMock(return_value=None), execute=AsyncMock())
        with self.assertRaises(HTTPException):
            await DoctorSharingService(db).doctor_context(2, 3, 1, 5)
        db.execute.assert_not_awaited()

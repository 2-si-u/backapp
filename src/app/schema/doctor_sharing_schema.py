from pydantic import BaseModel, ConfigDict, Field, StrictBool


class MaternalSharingUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    share_symptoms: StrictBool
    share_guardian_contacts: StrictBool
    expected_version: int = Field(ge=1)


class GuardianSharingUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    share_contact: StrictBool
    expected_version: int = Field(ge=1)

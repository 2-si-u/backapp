from typing import Literal
from pydantic import BaseModel, ConfigDict, Field


class CareRequestCreateDTO(BaseModel):
    model_config = ConfigDict(extra="forbid")
    doctor_id: int = Field(gt=0)


class CareRequestDecisionDTO(BaseModel):
    model_config = ConfigDict(extra="forbid")
    decision: Literal["APPROVED", "REJECTED"]

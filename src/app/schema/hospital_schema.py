from pydantic import BaseModel
from app.enum.hospital_enum import HospitalTypeEnum

# VO (ERD 테이블: hospitals / 병원)
class HospitalVO(BaseModel):
    id: int

    hospital_latitude: float
    hospital_longitude: float
    hospital_type: HospitalTypeEnum
    hospital_name: str
    hospital_address: str
    hospital_phone: str | None = None
    hospital_night_service: bool | None = None
    from_delivery_list: bool = True
    from_obgyn_list: bool = False


class NestepHospitalVO(BaseModel):
    # 공개하는 값은 기관 기본정보뿐입니다. 의사 식별자·이름·인원수는 포함하지 않습니다.
    id: int
    hospital_latitude: float
    hospital_longitude: float
    hospital_type: HospitalTypeEnum
    hospital_name: str
    hospital_address: str
    hospital_phone: str | None = None

    from_delivery_list: bool = False
    from_obgyn_list: bool = True
    hospital_night_service: bool | None = None

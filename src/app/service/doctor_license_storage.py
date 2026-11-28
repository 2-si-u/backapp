"""면허증 전용 비공개 버킷. 일반 게시물용 공개 S3 경로와 섞지 않습니다."""
import io
import os
import re
import uuid
import warnings
from PIL import Image, ImageOps, UnidentifiedImageError
from botocore.exceptions import BotoCoreError, ClientError
from fastapi import Depends, HTTPException, UploadFile
from starlette.concurrency import run_in_threadpool
from app.infrastructure.s3 import get_s3_client

MAX_IMAGE_BYTES = 5 * 1024 * 1024
MAX_IMAGE_PIXELS = 20_000_000


def normalize_license(raw: bytes) -> bytes:
    if not raw or len(raw) > MAX_IMAGE_BYTES:
        raise HTTPException(422, "면허증 이미지는 5MB 이하로 선택해 주세요.")
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("error", Image.DecompressionBombWarning)
            with Image.open(io.BytesIO(raw)) as image:
                if image.format not in {"JPEG", "PNG", "WEBP"} or image.width * image.height > MAX_IMAGE_PIXELS:
                    raise ValueError()
                image.verify()
            with Image.open(io.BytesIO(raw)) as image:
                # EXIF 및 원본 파일명을 보관하지 않고 방향만 적용한 JPEG로 저장합니다.
                image = ImageOps.exif_transpose(image).convert("RGB")
                output = io.BytesIO()
                image.save(output, format="JPEG", quality=95)
                result = output.getvalue()
                if len(result) > MAX_IMAGE_BYTES:
                    raise ValueError()
                return result
    except (UnidentifiedImageError, OSError, ValueError, Image.DecompressionBombError, Image.DecompressionBombWarning):
        raise HTTPException(422, "JPG·PNG·WEBP 형식의 정상적인 면허증 이미지를 선택해 주세요.") from None


class DoctorLicenseStorage:
    def __init__(self, client):
        self.client = client

    @staticmethod
    def bucket():
        value = os.getenv("DOCTOR_VERIFICATION_S3_BUCKET", "").strip()
        if not value:
            raise HTTPException(503, "면허증 비공개 저장소 설정이 필요합니다.")
        return value

    @staticmethod
    def prefix():
        env = os.getenv("APP_ENV", "dev")
        if env not in {"dev", "staging", "prod"}:
            raise HTTPException(503, "파일 저장 환경 설정을 확인해 주세요.")
        return f"{env}/doctor-verifications/"

    async def upload(self, file: UploadFile) -> str:
        raw = await file.read(MAX_IMAGE_BYTES + 1)
        normalized = await run_in_threadpool(normalize_license, raw)
        bucket = self.bucket()
        key = f"{self.prefix()}{uuid.uuid4()}/{uuid.uuid4()}.jpg"
        try:
            block = (await self.client.get_public_access_block(Bucket=bucket))["PublicAccessBlockConfiguration"]
            if not all(block.get(k) for k in ("BlockPublicAcls", "IgnorePublicAcls", "BlockPublicPolicy", "RestrictPublicBuckets")):
                raise HTTPException(503, "면허증 저장소의 공개 차단 설정을 확인해 주세요.")
            await self.client.put_object(Bucket=bucket, Key=key, Body=normalized,
                ContentType="image/jpeg", ServerSideEncryption="AES256", CacheControl="private, no-store")
        except (ClientError, BotoCoreError):
            raise HTTPException(503, "면허증 저장소에 연결하지 못했습니다. 잠시 후 다시 시도해 주세요.") from None
        return key

    async def delete(self, key):
        await self.client.delete_object(Bucket=self.bucket(), Key=key)

    async def view_url(self, key):
        prefix = re.escape(self.prefix())
        if not key or not re.fullmatch(prefix + r"[0-9a-f-]{36}/[0-9a-f-]{36}\.jpg", key):
            raise HTTPException(404, "등록된 면허증 이미지가 없습니다.")
        try:
            return await self.client.generate_presigned_url("get_object", Params={
                "Bucket": self.bucket(), "Key": key, "ResponseContentType": "image/jpeg",
                "ResponseCacheControl": "private, no-store", "ResponseContentDisposition": "inline",
            }, ExpiresIn=120)
        except (ClientError, BotoCoreError):
            raise HTTPException(503, "면허증 이미지를 불러오지 못했습니다.") from None


def get_doctor_license_storage(client=Depends(get_s3_client)):
    return DoctorLicenseStorage(client)

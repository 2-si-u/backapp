import json
import logging
import os
from dotenv import load_dotenv
from botocore.config import Config
from botocore.exceptions import ClientError
import aioboto3
from fastapi import FastAPI, Request
from contextlib import asynccontextmanager
from app.enum.s3_enum import S3Folder

load_dotenv()

AWS_ACCESS_KEY_ID=os.getenv("AWS_ACCESS_KEY_ID")
AWS_SECRET_ACCESS_KEY=os.getenv("AWS_SECRET_ACCESS_KEY")
AWS_REGION=os.getenv("AWS_REGION")
AWS_S3_BUCKET=os.getenv("AWS_S3_BUCKET")
# 개발용 설정입니다. 운영에서는 켜지 않아야 버킷이 자동으로 생기지 않습니다.
S3_AUTO_CREATE_BUCKET = os.getenv("S3_AUTO_CREATE_BUCKET", "").lower() == "true"

logger = logging.getLogger(__name__)

session = aioboto3.Session()

s3_config = Config(
    signature_version="s3v4",
    s3={"addressing_style": "virtual"}
)

async def ensure_bucket(client, bucket: str, region: str):
    """버킷이 없을 때만 만듭니다. 이미 있는 버킷의 설정은 바꾸지 않습니다."""
    try:
        await client.head_bucket(Bucket=bucket)
        return
    except ClientError as error:
        if error.response["Error"]["Code"] not in {"404", "NoSuchBucket"}:
            raise

    params = {"Bucket": bucket}
    if region != "us-east-1":
        params["CreateBucketConfiguration"] = {"LocationConstraint": region}
    await client.create_bucket(**params)

    # 공개 URL로 보여 주는 업로드 폴더만 읽기를 공개합니다. 그 밖의 경로(profiles/ 등)는 비공개입니다.
    await client.put_public_access_block(Bucket=bucket, PublicAccessBlockConfiguration={
        "BlockPublicAcls": True, "IgnorePublicAcls": True,
        "BlockPublicPolicy": False, "RestrictPublicBuckets": False,
    })
    await client.put_bucket_policy(Bucket=bucket, Policy=json.dumps({
        "Version": "2012-10-17",
        "Statement": [{
            "Effect": "Allow", "Principal": "*", "Action": "s3:GetObject",
            "Resource": [f"arn:aws:s3:::{bucket}/{folder.value}/*" for folder in S3Folder],
        }],
    }))
    print(f"S3 버킷 생성 완료: {bucket}")


@asynccontextmanager
async def start_s3_client(app: FastAPI):
    async with session.client(
        "s3",
        aws_access_key_id=AWS_ACCESS_KEY_ID,
        aws_secret_access_key=AWS_SECRET_ACCESS_KEY,
        region_name=AWS_REGION,
        config=s3_config
    ) as client:
        app.state.s3 = client

        if S3_AUTO_CREATE_BUCKET:
            # 버킷 준비에 실패해도 업로드를 제외한 기능은 쓸 수 있도록 서버는 계속 시작합니다.
            try:
                await ensure_bucket(client, AWS_S3_BUCKET, AWS_REGION)
            except Exception:
                logger.warning("S3 버킷을 준비하지 못했습니다. 버킷만 생기고 설정이 빠졌다면 삭제 후 다시 시작해 주세요.", exc_info=True)

        try:
            yield

        finally:
            pass


# 의존성 주입 팩토리 함수
def get_s3_client(request: Request):
    return request.app.state.s3

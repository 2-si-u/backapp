"""로컬 관리자와 면허증 전용 비공개 버킷을 준비합니다. 기존 공개 버킷은 변경하지 않습니다."""
import argparse
import hashlib
import os
from pathlib import Path
import secrets
import sys
import boto3
from botocore.exceptions import ClientError
from dotenv import dotenv_values, set_key

ROOT = Path(__file__).resolve().parents[1]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--bucket", help="신규 면허증 전용 비공개 버킷 이름")
    args = parser.parse_args()
    env_path = ROOT / ".env"
    env = dotenv_values(env_path)
    if not env.get("ADMIN_USERNAME") or not env.get("ADMIN_PASSWORD_HASH"):
        password = secrets.token_urlsafe(24)
        salt = secrets.token_hex(16)
        digest = hashlib.pbkdf2_hmac("sha256", password.encode(), bytes.fromhex(salt), 600_000).hex()
        set_key(env_path, "ADMIN_USERNAME", "admin")
        set_key(env_path, "ADMIN_PASSWORD_HASH", f"pbkdf2_sha256$600000${salt}${digest}")
        (ROOT / ".admin-local-credentials.txt").write_text(f"관리자 페이지: http://localhost:3002\n아이디: admin\n비밀번호: {password}\n로컬 개발용입니다. 공유·커밋하지 마세요.\n", encoding="utf-8")
        print("로컬 관리자 생성: .admin-local-credentials.txt (비밀번호는 출력하지 않음)")
    set_key(env_path, "ADMIN_FRONTEND_URL", env.get("ADMIN_FRONTEND_URL") or "http://localhost:3002")
    if args.bucket:
        existing = env.get("DOCTOR_VERIFICATION_S3_BUCKET")
        if existing and existing != args.bucket:
            raise RuntimeError("이미 다른 면허증 버킷이 설정돼 있습니다. 자동 변경하지 않습니다.")
        if args.bucket == env.get("AWS_S3_BUCKET"):
            raise RuntimeError("기존 일반 파일 버킷은 변경하지 않습니다.")
        region = env["AWS_REGION"]
        s3 = boto3.client("s3", region_name=region, aws_access_key_id=env.get("AWS_ACCESS_KEY_ID"), aws_secret_access_key=env.get("AWS_SECRET_ACCESS_KEY"))
        try:
            s3.head_bucket(Bucket=args.bucket)
            # 이미 있는 버킷을 임의로 비공개로 바꾸지 않습니다. 설정만 검사합니다.
            block = s3.get_public_access_block(Bucket=args.bucket)["PublicAccessBlockConfiguration"]
            if not all(block.values()):
                raise RuntimeError("기존 버킷의 공개 차단 설정을 확인해 주세요.")
        except ClientError as error:
            if error.response["Error"]["Code"] not in {"404", "NoSuchBucket"}:
                raise
            params = {"Bucket": args.bucket, "ObjectOwnership": "BucketOwnerEnforced"}
            if region != "us-east-1":
                params["CreateBucketConfiguration"] = {"LocationConstraint": region}
            s3.create_bucket(**params)
            s3.put_public_access_block(Bucket=args.bucket, PublicAccessBlockConfiguration={
                "BlockPublicAcls": True, "IgnorePublicAcls": True, "BlockPublicPolicy": True, "RestrictPublicBuckets": True})
            s3.put_bucket_encryption(Bucket=args.bucket, ServerSideEncryptionConfiguration={"Rules": [{"ApplyServerSideEncryptionByDefault": {"SSEAlgorithm": "AES256"}}]})
        set_key(env_path, "DOCTOR_VERIFICATION_S3_BUCKET", args.bucket)
        if not env.get("APP_ENV"):
            set_key(env_path, "APP_ENV", "dev")
        print("면허증 전용 비공개 버킷 준비 완료:", args.bucket)


if __name__ == "__main__":
    try:
        main()
    except ClientError as error:
        print("AWS 설정 실패:", error.response["Error"]["Code"], "- 필요한 S3 권한을 확인해 주세요.")
        sys.exit(1)

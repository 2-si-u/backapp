"""서버 시작 시 S3 버킷 준비. 실제 AWS에는 요청하지 않습니다."""
import json
import unittest
from unittest.mock import AsyncMock

from botocore.exceptions import ClientError

from app.infrastructure.s3 import ensure_bucket


def head_error(code):
    return ClientError({"Error": {"Code": code}}, "HeadBucket")


class EnsureBucketTests(unittest.IsolatedAsyncioTestCase):
    async def test_existing_bucket_is_left_alone(self):
        client = AsyncMock()
        await ensure_bucket(client, "bucket", "ap-northeast-2")
        client.create_bucket.assert_not_called()
        client.put_bucket_policy.assert_not_called()

    async def test_missing_bucket_is_created_with_only_upload_folders_public(self):
        client = AsyncMock()
        client.head_bucket.side_effect = head_error("404")
        await ensure_bucket(client, "bucket", "ap-northeast-2")
        client.create_bucket.assert_awaited_once_with(
            Bucket="bucket", CreateBucketConfiguration={"LocationConstraint": "ap-northeast-2"})
        policy = json.loads(client.put_bucket_policy.await_args.kwargs["Policy"])
        self.assertEqual(policy["Statement"][0]["Resource"],
                         ["arn:aws:s3:::bucket/post/*", "arn:aws:s3:::bucket/profile/*"])

    async def test_forbidden_bucket_is_not_created(self):
        client = AsyncMock()
        client.head_bucket.side_effect = head_error("403")
        with self.assertRaises(ClientError):
            await ensure_bucket(client, "bucket", "ap-northeast-2")
        client.create_bucket.assert_not_called()

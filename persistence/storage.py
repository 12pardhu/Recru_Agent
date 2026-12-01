"""Private S3-compatible object storage adapter.

No public ACLs are set. Production calls fail closed when bucket credentials are
missing; there is intentionally no silent local-filesystem fallback.
"""
import hashlib
import os
import re
import uuid
from dataclasses import dataclass
from urllib.parse import quote

@dataclass(frozen=True)
class StoredObject:
    key: str
    sha256: str
    size_bytes: int
    content_type: str

class PrivateObjectStorage:
    def __init__(self, client=None, *, bucket=None, endpoint_url=None):
        self.bucket = bucket or os.getenv("OBJECT_STORAGE_BUCKET", "")
        endpoint_url = endpoint_url or os.getenv("OBJECT_STORAGE_ENDPOINT", "")
        self.access_key = os.getenv("OBJECT_STORAGE_ACCESS_KEY", "")
        self.secret_key = os.getenv("OBJECT_STORAGE_SECRET_KEY", "")
        if client is None:
            if not all((self.bucket, endpoint_url, self.access_key, self.secret_key)):
                raise RuntimeError("Private object storage is not configured. Set OBJECT_STORAGE_BUCKET, OBJECT_STORAGE_ENDPOINT, OBJECT_STORAGE_ACCESS_KEY and OBJECT_STORAGE_SECRET_KEY.")
            import boto3
            client = boto3.client("s3", endpoint_url=endpoint_url,
                aws_access_key_id=self.access_key, aws_secret_access_key=self.secret_key,
                region_name=os.getenv("OBJECT_STORAGE_REGION", "auto"))
        self.client = client

    @staticmethod
    def safe_filename(filename: str) -> str:
        name = os.path.basename(filename or "document").replace("\\", "_")
        name = re.sub(r"[^A-Za-z0-9._-]+", "_", name).strip("._")
        return (name or "document")[:180]

    def put(self, body: bytes, *, owner_type: str, owner_id: str,
            document_type: str, filename: str, content_type: str) -> StoredObject:
        if not body: raise ValueError("Empty documents cannot be stored.")
        if len(body) > 15 * 1024 * 1024: raise ValueError("Document exceeds the 15 MB limit.")
        if not re.fullmatch(r"[a-z_]{2,40}", owner_type): raise ValueError("Invalid owner type.")
        if not re.fullmatch(r"[A-Za-z0-9_-]{1,100}", str(owner_id)): raise ValueError("Invalid owner identifier.")
        if not re.fullmatch(r"[a-z_]{2,40}", document_type): raise ValueError("Invalid document type.")
        key = f"{owner_type}/{owner_id}/{document_type}/{uuid.uuid4().hex}-{self.safe_filename(filename)}"
        digest = hashlib.sha256(body).hexdigest()
        self.client.put_object(Bucket=self.bucket, Key=key, Body=body,
            ContentType=content_type or "application/octet-stream",
            Metadata={"sha256": digest, "owner-type": owner_type, "owner-id": str(owner_id)},
            ServerSideEncryption=os.getenv("OBJECT_STORAGE_SSE", "AES256"))
        return StoredObject(key=key, sha256=digest, size_bytes=len(body),
                            content_type=content_type or "application/octet-stream")

    def presigned_get(self, key: str, expires_seconds: int = 300) -> str:
        if expires_seconds < 30 or expires_seconds > 900: raise ValueError("Signed URL expiry must be 30–900 seconds.")
        return self.client.generate_presigned_url("get_object",
            Params={"Bucket": self.bucket, "Key": key}, ExpiresIn=expires_seconds)

    def delete(self, key: str):
        self.client.delete_object(Bucket=self.bucket, Key=key)

"""File storage behind a small interface (local disk in the MVP, S3-compatible later)."""

import re
import shutil
import uuid
from pathlib import Path
from typing import Protocol

import anyio

_KEY_PATTERN = re.compile(r"^[0-9a-f-]{36}/[0-9a-f-]{36}$")


def storage_key(company_id: uuid.UUID, document_id: uuid.UUID) -> str:
    """Per-tenant path. Built only from UUIDs, never from user-supplied file names."""
    return f"{company_id}/{document_id}"


class StorageBackend(Protocol):
    async def put(self, key: str, data: bytes) -> None: ...
    async def get(self, key: str) -> bytes: ...
    async def delete(self, key: str) -> None: ...
    async def delete_company(self, company_id: uuid.UUID) -> None: ...


class LocalStorage:
    def __init__(self, root: str | Path) -> None:
        self.root = Path(root).resolve()

    def _path(self, key: str) -> Path:
        if not _KEY_PATTERN.fullmatch(key):
            raise ValueError("invalid storage key")
        path = (self.root / key).resolve()
        if self.root not in path.parents:
            raise ValueError("storage key escapes root")
        return path

    async def put(self, key: str, data: bytes) -> None:
        path = self._path(key)
        await anyio.to_thread.run_sync(lambda: _atomic_write(path, data))

    async def get(self, key: str) -> bytes:
        path = self._path(key)
        return await anyio.to_thread.run_sync(path.read_bytes)

    async def delete(self, key: str) -> None:
        path = self._path(key)
        await anyio.to_thread.run_sync(lambda: path.unlink(missing_ok=True))

    async def delete_company(self, company_id: uuid.UUID) -> None:
        """Removes all files of a company (final deletion)."""
        directory = (self.root / str(uuid.UUID(str(company_id)))).resolve()
        if directory.parent != self.root:
            raise ValueError("invalid company directory")
        await anyio.to_thread.run_sync(lambda: shutil.rmtree(directory, ignore_errors=True))


def _atomic_write(path: Path, data: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    tmp = path.with_suffix(".tmp")
    tmp.write_bytes(data)
    tmp.replace(path)

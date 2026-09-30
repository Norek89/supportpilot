"""Malware scanning of uploads via ClamAV (clamd INSTREAM protocol)."""

import asyncio
import struct
from dataclasses import dataclass
from typing import Protocol

_CHUNK = 64 * 1024


@dataclass(frozen=True, slots=True)
class ScanResult:
    clean: bool
    signature: str | None = None


class ScannerUnavailable(Exception):
    pass


class MalwareScanner(Protocol):
    async def scan(self, data: bytes) -> ScanResult: ...


class ClamAVScanner:
    def __init__(self, host: str, port: int, timeout: float = 30.0) -> None:
        self.host, self.port, self.timeout = host, port, timeout

    async def scan(self, data: bytes) -> ScanResult:
        try:
            return await asyncio.wait_for(self._scan(data), timeout=self.timeout)
        except (OSError, TimeoutError, asyncio.IncompleteReadError) as exc:
            # Fail closed: an upload is never accepted without a successful scan.
            raise ScannerUnavailable(str(exc)) from exc

    async def _scan(self, data: bytes) -> ScanResult:
        reader, writer = await asyncio.open_connection(self.host, self.port)
        try:
            writer.write(b"zINSTREAM\0")
            for offset in range(0, len(data), _CHUNK):
                chunk = data[offset : offset + _CHUNK]
                writer.write(struct.pack(">I", len(chunk)) + chunk)
                await writer.drain()
            writer.write(struct.pack(">I", 0))
            await writer.drain()
            reply = (await reader.readuntil(b"\0")).rstrip(b"\0").decode(errors="replace")
        finally:
            writer.close()
            await writer.wait_closed()
        return parse_clamd_reply(reply)


def parse_clamd_reply(reply: str) -> ScanResult:
    # "stream: OK" | "stream: Eicar-Test-Signature FOUND" | "INSTREAM size limit exceeded. ERROR"
    if reply.endswith(" OK"):
        return ScanResult(clean=True)
    if reply.endswith(" FOUND"):
        signature = reply.split(":", 1)[-1].removesuffix(" FOUND").strip()
        return ScanResult(clean=False, signature=signature)
    raise ScannerUnavailable(f"unexpected clamd reply: {reply[:100]}")


class DisabledScanner:
    """Only for development/tests (production refuses CLAMAV_ENABLED=false)."""

    async def scan(self, data: bytes) -> ScanResult:
        return ScanResult(clean=True)

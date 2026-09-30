"""Run a read-only system command and hand back its text."""

from __future__ import annotations

import asyncio


async def run_text(command: list[str], *, timeout_seconds: float = 10.0) -> str | None:
    """Output of `command`, or None if it cannot run, times out or fails to start.

    The probe features are conveniences, so a missing binary or a hung command
    must degrade to "no information" and never propagate.
    """
    try:
        process = await asyncio.create_subprocess_exec(
            *command,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.DEVNULL,
        )
    except (OSError, ValueError):
        return None

    try:
        stdout, _ = await asyncio.wait_for(process.communicate(), timeout=timeout_seconds)
    except (asyncio.TimeoutError, TimeoutError):
        process.kill()
        await process.wait()
        return None

    return stdout.decode(errors="replace")

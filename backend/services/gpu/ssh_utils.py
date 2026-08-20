"""SSH remote command execution for GPU instances."""

from __future__ import annotations

import logging
import subprocess
import tempfile
from pathlib import Path

logger = logging.getLogger(__name__)


class SshExecutionError(RuntimeError):
    pass


def execute_ssh_command(
    *,
    host: str,
    username: str,
    command: str,
    password: str | None = None,
    private_key: str | None = None,
    port: int = 22,
    timeout: int = 300,
) -> str:
    """Execute a command over SSH using key or password auth."""
    if not host:
        raise SshExecutionError("SSH host is required.")

    ssh_base = [
        "ssh",
        "-o",
        "StrictHostKeyChecking=no",
        "-o",
        "UserKnownHostsFile=/dev/null",
        "-o",
        f"ConnectTimeout={min(timeout, 60)}",
        "-p",
        str(port),
    ]

    key_file: Path | None = None
    try:
        if private_key:
            key_file = Path(tempfile.mktemp(suffix=".pem"))
            key_file.write_text(private_key)
            key_file.chmod(0o600)
            ssh_base.extend(["-i", str(key_file)])

        target = f"{username}@{host}"
        full_cmd = [*ssh_base, target, command]

        if password and not private_key:
            full_cmd = [
                "sshpass",
                "-p",
                password,
                *ssh_base,
                target,
                command,
            ]

        result = subprocess.run(
            full_cmd,
            capture_output=True,
            text=True,
            timeout=timeout,
            check=False,
        )
        if result.returncode != 0:
            stderr = (result.stderr or "").strip()
            raise SshExecutionError(
                f"SSH command failed (exit {result.returncode}): {stderr or result.stdout}"
            )
        return (result.stdout or "").strip()
    except subprocess.TimeoutExpired as exc:
        raise SshExecutionError(f"SSH command timed out after {timeout}s") from exc
    finally:
        if key_file and key_file.exists():
            key_file.unlink(missing_ok=True)


def parse_nvidia_smi(output: str) -> dict[str, str | float]:
    """Parse nvidia-smi CSV output into gpu details."""
    lines = [line.strip() for line in output.splitlines() if line.strip()]
    if not lines:
        return {}

    parts = lines[0].split(", ")
    if len(parts) < 5:
        return {"raw_output": output}

    name = parts[0].strip()
    memory_str = parts[1].replace(" MiB", "").strip()
    driver = parts[2].strip()
    cuda = parts[3].strip()

    try:
        vram_gb = round(float(memory_str) / 1024, 2)
    except ValueError:
        vram_gb = 0.0

    return {
        "gpu_model": name,
        "vram_gb": vram_gb,
        "driver_version": driver,
        "cuda_version": cuda,
        "raw_output": output,
    }

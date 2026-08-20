"""Turn a bare cloud VM into a ready GPU training/inference worker.

Centralises the cross-provider concerns:
  * cloud-init / user-data generation (Docker + NVIDIA toolkit + worker container)
  * remote command execution over SSH
  * nvidia-smi parsing for hardware details and live metrics
  * worker readiness / health checks

Providers delegate here so the bootstrap recipe lives in exactly one place.
"""

from __future__ import annotations

import logging
import subprocess
import tempfile
import textwrap
from pathlib import Path

from backend.gpu.domain import GpuHardware, GpuMetrics, GpuProviderError
from backend.gpu.services.worker_env import build_training_worker_env

logger = logging.getLogger(__name__)

WORKER_PORT = 8080
WORKER_READY_MARKER = "/var/log/kaithi-gpu-worker-ready"

_NVIDIA_SMI_HW = (
    "nvidia-smi --query-gpu=name,memory.total,driver_version "
    "--format=csv,noheader,nounits"
)
_NVIDIA_SMI_METRICS = (
    "nvidia-smi --query-gpu=utilization.gpu,memory.used,memory.total,"
    "temperature.gpu,power.draw --format=csv,noheader,nounits"
)


def worker_bootstrap_env(*, purpose: str, provider: str = "cloud") -> dict[str, str]:
    """Default env vars injected into cloud GPU worker startup scripts."""
    return build_training_worker_env(purpose=purpose, provider=provider)


# --------------------------------------------------------------------------
# Bootstrap (cloud-init / user-data)
# --------------------------------------------------------------------------


def build_user_data(
    *,
    provider: str,
    worker_image: str,
    extra_env: dict[str, str] | None = None,
    use_cloud_config: bool = False,
) -> str:
    """Generate a startup script that installs Docker + NVIDIA toolkit and
    launches the kaithi training worker container.

    ``use_cloud_config`` returns a ``#cloud-config`` doc (DigitalOcean); otherwise
    a plain ``#!/bin/bash`` user-data script (AWS EC2).
    """
    env = {"GPU_PROVIDER": provider, "TRAINING_SIMULATION": "false"}
    env.update(extra_env or {})
    docker_env_flags = " ".join(f"-e {k}={_sh_quote(v)}" for k, v in env.items())

    if use_cloud_config:
        return textwrap.dedent(
            f"""\
            #cloud-config
            package_update: true
            packages:
              - docker.io
              - curl
            runcmd:
              - curl -fsSL https://get.docker.com | sh
              - systemctl enable docker
              - systemctl start docker
              - docker pull {worker_image} || true
              - docker rm -f kaithi-training-worker 2>/dev/null || true
              - docker run -d --restart unless-stopped --gpus all --name kaithi-training-worker -p {WORKER_PORT}:8080 {docker_env_flags} {worker_image}
              - touch {WORKER_READY_MARKER}
            """
        )

    env_exports = "\n".join(f"export {k}={_sh_quote(v)}" for k, v in env.items())
    return textwrap.dedent(
        f"""\
        #!/bin/bash
        set -euxo pipefail
        exec > /var/log/kaithi-gpu-bootstrap.log 2>&1

        {env_exports}

        if ! command -v docker >/dev/null 2>&1; then
          curl -fsSL https://get.docker.com | sh
        fi
        systemctl enable docker || true
        systemctl start docker || true

        if ! dpkg -s nvidia-container-toolkit >/dev/null 2>&1; then
          distribution=$(. /etc/os-release; echo "${{ID}}${{VERSION_ID}}")
          curl -fsSL https://nvidia.github.io/libnvidia-container/gpgkey \\
            | gpg --dearmor -o /usr/share/keyrings/nvidia-container-toolkit-keyring.gpg || true
          curl -s -L "https://nvidia.github.io/libnvidia-container/${{distribution}}/libnvidia-container.list" \\
            | sed 's#deb https://#deb [signed-by=/usr/share/keyrings/nvidia-container-toolkit-keyring.gpg] https://#g' \\
            | tee /etc/apt/sources.list.d/nvidia-container-toolkit.list || true
          apt-get update || true
          apt-get install -y nvidia-container-toolkit || true
          nvidia-ctk runtime configure --runtime=docker || true
          systemctl restart docker || true
        fi

        docker rm -f kaithi-training-worker 2>/dev/null || true
        docker pull {worker_image} || true
        docker run -d --restart unless-stopped --gpus all \\
          --name kaithi-training-worker \\
          -p {WORKER_PORT}:8080 \\
          {docker_env_flags} \\
          {worker_image}

        touch {WORKER_READY_MARKER}
        """
    )


def _sh_quote(value: str) -> str:
    return "'" + str(value).replace("'", "'\"'\"'") + "'"


# --------------------------------------------------------------------------
# Remote execution over SSH
# --------------------------------------------------------------------------


def run_ssh(
    *,
    host: str,
    username: str,
    command: str,
    private_key: str | None = None,
    password: str | None = None,
    port: int = 22,
    timeout: int = 120,
) -> str:
    """Execute a command on a remote host via SSH (key or password auth)."""
    if not host:
        raise GpuProviderError("SSH host is required for remote execution.")

    base = [
        "ssh",
        "-o", "StrictHostKeyChecking=no",
        "-o", "UserKnownHostsFile=/dev/null",
        "-o", f"ConnectTimeout={min(timeout, 60)}",
        "-p", str(port),
    ]

    key_file: Path | None = None
    try:
        if private_key:
            key_file = Path(tempfile.mktemp(suffix=".pem"))
            key_file.write_text(private_key)
            key_file.chmod(0o600)
            base.extend(["-i", str(key_file)])

        target = f"{username}@{host}"
        cmd = [*base, target, command]
        if password and not private_key:
            cmd = ["sshpass", "-p", password, *base, target, command]

        result = subprocess.run(
            cmd, capture_output=True, text=True, timeout=timeout, check=False
        )
        if result.returncode != 0:
            raise GpuProviderError(
                f"SSH command failed (exit {result.returncode}): "
                f"{(result.stderr or result.stdout or '').strip()}"
            )
        return (result.stdout or "").strip()
    except subprocess.TimeoutExpired as exc:
        raise GpuProviderError(f"SSH command timed out after {timeout}s") from exc
    finally:
        if key_file and key_file.exists():
            key_file.unlink(missing_ok=True)


# --------------------------------------------------------------------------
# nvidia-smi parsing
# --------------------------------------------------------------------------


def hardware_command() -> str:
    return _NVIDIA_SMI_HW


def metrics_command() -> str:
    return _NVIDIA_SMI_METRICS


def parse_hardware(output: str, *, fallback_model: str = "unknown") -> GpuHardware:
    line = next((ln.strip() for ln in output.splitlines() if ln.strip()), "")
    parts = [p.strip() for p in line.split(",")]
    if len(parts) < 3:
        return GpuHardware(gpu_model=fallback_model, raw_output=output)
    name, vram_mb, driver = parts[0], parts[1], parts[2]
    return GpuHardware(
        gpu_model=name or fallback_model,
        vram_gb=_to_float(vram_mb, divide=1024),
        driver_version=driver or None,
        raw_output=output,
    )


def parse_metrics(output: str) -> GpuMetrics:
    line = next((ln.strip() for ln in output.splitlines() if ln.strip()), "")
    parts = [p.strip() for p in line.split(",")]
    if len(parts) < 3:
        return GpuMetrics(available=False, message="No GPU metrics returned.", raw={"raw": output})
    return GpuMetrics(
        gpu_utilization_pct=_to_float(parts[0]),
        memory_used_mb=_to_float(parts[1]),
        memory_total_mb=_to_float(parts[2]),
        temperature_c=_to_float(parts[3]) if len(parts) > 3 else None,
        power_watts=_to_float(parts[4]) if len(parts) > 4 else None,
        raw={"raw": output},
    )


def _to_float(value: str, *, divide: float = 1.0) -> float | None:
    try:
        return round(float(str(value).strip()) / divide, 2)
    except (TypeError, ValueError):
        return None

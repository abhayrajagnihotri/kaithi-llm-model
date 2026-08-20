"""Shared bootstrap and worker deployment helpers."""

from __future__ import annotations

import textwrap


def build_worker_bootstrap_script(
    *,
    worker_image: str,
    env_exports: list[str],
    docker_env_flags: str,
    worker_port: int = 8080,
) -> str:
    """Shell script to install Docker, NVIDIA toolkit, and start training worker."""
    env_block = "\n".join(env_exports)
    return textwrap.dedent(
        f"""\
        #!/bin/bash
        set -euxo pipefail
        exec > /var/log/kaithi-gpu-bootstrap.log 2>&1

        {env_block}

        if command -v nvidia-smi >/dev/null 2>&1; then
          nvidia-smi || true
        fi

        if ! command -v docker >/dev/null 2>&1; then
          curl -fsSL https://get.docker.com | sh
        fi
        systemctl enable docker || true
        systemctl start docker || true

        if ! dpkg -s nvidia-container-toolkit >/dev/null 2>&1; then
          if [ -f /etc/os-release ]; then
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
        fi

        docker rm -f kaithi-training-worker 2>/dev/null || true
        docker pull {worker_image} || true
        docker run -d --restart unless-stopped --gpus all \\
          --name kaithi-training-worker \\
          -p {worker_port}:8080 \\
          {docker_env_flags}\\
          {worker_image}

        touch /var/log/kaithi-gpu-worker-ready
        """
    )


def shell_export(key: str, value: str) -> str:
    escaped = value.replace("'", "'\"'\"'")
    return f"export {key}='{escaped}'"

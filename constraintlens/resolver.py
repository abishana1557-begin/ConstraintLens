"""Safe-ish wrapper around `uv pip compile`.

The resolver runs in a fresh temporary directory and does not install packages
into the user's active environment. It does contact the configured package
index unless offline mode is selected. Do not use this service to execute
untrusted build backends or arbitrary direct-URL dependencies.
"""
from __future__ import annotations

import os
import shutil
import subprocess
import tempfile
import time
from pathlib import Path

from .models import ResolverResult, ResolutionKind


CONFLICT_MARKERS = (
    "no solution found",
    "resolution impossible",
    "conflicting dependencies",
    "dependency conflict",
    "unsatisfiable",
)


def find_uv() -> str | None:
    """Return the uv executable path, if available."""
    return shutil.which("uv")


def _classify_failure(output: str) -> ResolutionKind:
    lowered = output.lower()
    if any(marker in lowered for marker in CONFLICT_MARKERS):
        return ResolutionKind.CONFLICT
    return ResolutionKind.ERROR


def resolve_requirements(
    requirements_text: str,
    *,
    python_version: str | None = None,
    offline: bool = False,
    timeout_seconds: int = 90,
    uv_executable: str | None = None,
) -> ResolverResult:
    """Resolve requirements using uv without installing into the current env.

    `uv pip compile` is used because the input is a requirements-style file.
    The compiled output is written only inside a temporary directory.
    """
    executable = uv_executable or find_uv()
    if not executable:
        return ResolverResult(
            kind=ResolutionKind.ERROR,
            command=[],
            returncode=None,
            message="uv was not found. Install it and ensure it is on PATH.",
        )

    with tempfile.TemporaryDirectory(prefix="constraintlens-") as temp_dir:
        workdir = Path(temp_dir)
        input_file = workdir / "input-requirements.txt"
        output_file = workdir / "compiled-requirements.txt"
        input_file.write_text(requirements_text, encoding="utf-8")

        command = [
            executable, "pip", "compile",
            str(input_file),
            "--output-file", str(output_file),
            "--quiet",
        ]
        if python_version:
            command.extend(["--python-version", python_version])
        if offline:
            command.append("--offline")

        env = os.environ.copy()
        # uv's normal shared cache remains enabled for speed. No environment is
        # activated or modified by this command.
        started = time.perf_counter()
        try:
            completed = subprocess.run(
                command,
                cwd=workdir,
                env=env,
                capture_output=True,
                text=True,
                timeout=timeout_seconds,
                check=False,
            )
            duration = time.perf_counter() - started
            stdout = completed.stdout or ""
            stderr = completed.stderr or ""
            compiled = ""
            if completed.returncode == 0 and output_file.exists():
                compiled = output_file.read_text(encoding="utf-8", errors="replace")
                kind = ResolutionKind.SUCCESS
                message = "Dependency resolution succeeded."
            else:
                kind = _classify_failure(stdout + "\n" + stderr)
                message = (
                    "Dependency constraints appear incompatible."
                    if kind == ResolutionKind.CONFLICT
                    else "The resolver failed for a reason that was not confidently "
                         "classified as a dependency conflict."
                )
            return ResolverResult(
                kind=kind,
                command=command,
                returncode=completed.returncode,
                stdout=stdout,
                stderr=stderr,
                duration_seconds=duration,
                compiled_requirements=compiled,
                message=message,
            )
        except subprocess.TimeoutExpired as exc:
            duration = time.perf_counter() - started
            return ResolverResult(
                kind=ResolutionKind.ERROR,
                command=command,
                returncode=None,
                stdout=exc.stdout.decode(errors="replace") if isinstance(exc.stdout, bytes) else (exc.stdout or ""),
                stderr=exc.stderr.decode(errors="replace") if isinstance(exc.stderr, bytes) else (exc.stderr or ""),
                duration_seconds=duration,
                message=f"uv exceeded the {timeout_seconds}-second timeout.",
            )
        except OSError as exc:
            return ResolverResult(
                kind=ResolutionKind.ERROR,
                command=command,
                returncode=None,
                message=f"Could not execute uv: {exc}",
            )

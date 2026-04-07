import subprocess

from .log import log


def run_cmd(
    cmd: list[str],
    timeout_s: int = 30,
    stdin_data: bytes | None = None,
) -> tuple[int, str, str]:
    log.debug("CMD: %s", " ".join(cmd))
    try:
        result = subprocess.run(cmd, input=stdin_data, capture_output=True, timeout=timeout_s)
        stdout = result.stdout.decode("utf-8", errors="replace")
        stderr = result.stderr.decode("utf-8", errors="replace")
        if result.returncode not in (0, 28):
            log.warning("CMD exited %d | stderr: %s", result.returncode, stderr.strip()[:300])
        else:
            log.debug("CMD rc=%d stdout_len=%d", result.returncode, len(stdout))
        return result.returncode, stdout, stderr
    except subprocess.TimeoutExpired:
        log.error("CMD timed out after %ds: %s", timeout_s, " ".join(cmd))
        return -1, "", "process_timeout"
    except FileNotFoundError:
        log.error("CMD not found: %s", cmd[0])
        return -127, "", "not_found"
    except Exception as exc:
        log.error("CMD exception: %s", exc)
        return -1, "", str(exc)

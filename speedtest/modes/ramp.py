import time
from pathlib import Path

from ..config import (
    CURL_MAX_TIME_S,
    RAMP_SIZES,
    RAMP_GAP_S,
    RAMP_100MB_TIMEOUT_S,
)
from ..curl import cf_download_url, run_cf_download
from ..log import log
from ..report import render_per_location_report
from ..stats import _col, _size_label, save_results
from ..vpn import disconnect_vpn
from . import for_each_destination


def cmd_ramp(args) -> None:
    live_file = Path(args.output) if args.output else None
    log.info("MODE: ramp — sizes %s, gap=%ds", [_size_label(s) for s in RAMP_SIZES], RAMP_GAP_S)

    def run_test(dest, ct, latency, colo):
        downloads: list[dict] = []
        for i, size in enumerate(RAMP_SIZES):
            log.info("Waiting %ds…", RAMP_GAP_S)
            time.sleep(RAMP_GAP_S)
            label = _size_label(size)
            url = cf_download_url(size)
            timeout = RAMP_100MB_TIMEOUT_S if size >= 50 * 1024 * 1024 else CURL_MAX_TIME_S
            speed = run_cf_download(url, label, max_time_s=timeout)
            downloads.append({"size_bytes": size, "size_label": label, "speed_mbits": speed})
        return {"downloads": downloads}

    all_results = for_each_destination("ramp", run_test, live_file=live_file)

    report = render_per_location_report(
        title_lines=[
            "RAMP DOWNLOAD TEST",
            f"Sizes: {', '.join(_size_label(s) for s in RAMP_SIZES)}  |  {RAMP_GAP_S}s between each",
        ],
        all_results=all_results,
        columns=[("Size", "size_label", 8), ("Speed (Mbit/s)", "speed_mbits", 15)],
        row_fields=lambda d: [f"{d['size_label']:>8}", _col(d["speed_mbits"], 15)],
    )
    save_results({"_report": report, "mode": "ramp", "results": all_results}, "ramp")
    disconnect_vpn()

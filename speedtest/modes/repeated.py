import time
from pathlib import Path

from ..config import CF_DL_10MB, REPEATED_COUNT, REPEATED_GAP_S
from ..curl import run_cf_download
from ..log import log
from ..report import render_per_location_report
from ..stats import _mean, _stdev, _col, save_results
from ..vpn import disconnect_vpn
from . import for_each_destination


def cmd_repeated(args) -> None:
    live_file = Path(args.output) if args.output else None
    log.info("MODE: repeated — %d × 10 MB download, gap=%ds after first", REPEATED_COUNT, REPEATED_GAP_S)

    def run_test(dest, ct, latency, colo):
        downloads: list[dict] = []
        for i in range(1, REPEATED_COUNT + 1):
            if i > 1:
                log.info("Waiting %ds before download %d…", REPEATED_GAP_S, i)
                time.sleep(REPEATED_GAP_S)
            else:
                log.info("Download %d: immediately after connect", i)
            speed = run_cf_download(CF_DL_10MB, f"10MB-#{i}")
            downloads.append({"run": i, "gap_before_s": 0 if i == 1 else REPEATED_GAP_S,
                              "speed_mbits": speed})
        speeds = [d["speed_mbits"] for d in downloads if d["speed_mbits"] is not None]
        return {
            "downloads": downloads,
            "mean": round(_mean(speeds), 2) if speeds else None,
            "stdev": round(_stdev(speeds), 2) if speeds else None,
        }

    all_results = for_each_destination("repeated", run_test, live_file=live_file)

    report = render_per_location_report(
        title_lines=[
            "REPEATED DOWNLOAD TEST",
            f"{REPEATED_COUNT} × 10 MB  |  first: immediately after connect  |  then: {REPEATED_GAP_S}s gaps",
        ],
        all_results=all_results,
        columns=[("#", "run", 3), ("Gap(s)", "gap_before_s", 7), ("Speed (Mbit/s)", "speed_mbits", 15)],
        row_fields=lambda d: [f"{d['run']:>3}", f"{d['gap_before_s']:>7}", _col(d["speed_mbits"], 15)],
        include_summary=True,
    )
    save_results({"_report": report, "mode": "repeated", "results": all_results}, "repeated")
    disconnect_vpn()

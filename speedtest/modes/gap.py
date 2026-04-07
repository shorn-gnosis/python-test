import time
from pathlib import Path

from ..config import CF_DL_10MB, GAP_WARMUP_S, GAP_SCHEDULE
from ..curl import run_cf_download
from ..log import log
from ..report import render_per_location_report
from ..stats import _mean, _stdev, _col, save_results
from ..vpn import disconnect_vpn
from . import for_each_destination


def cmd_gap(args) -> None:
    live_file = Path(args.output) if args.output else None
    log.info("MODE: gap — %d downloads, warmup=%ds, gaps=%s",
             len(GAP_SCHEDULE), GAP_WARMUP_S, GAP_SCHEDULE)

    def run_test(dest, ct, latency, colo):
        log.info("Warmup: waiting %ds…", GAP_WARMUP_S)
        time.sleep(GAP_WARMUP_S)
        downloads: list[dict] = []
        for i, gap in enumerate(GAP_SCHEDULE, 1):
            if gap > 0:
                log.info("Waiting %ds before download %d…", gap, i)
                time.sleep(gap)
            else:
                log.info("Download %d: no gap", i)
            speed = run_cf_download(CF_DL_10MB, f"10MB-gap{gap}s-#{i}")
            downloads.append({"run": i, "gap_before_s": gap, "speed_mbits": speed})
        speeds = [d["speed_mbits"] for d in downloads if d["speed_mbits"] is not None]
        return {
            "downloads": downloads,
            "mean": round(_mean(speeds), 2) if speeds else None,
            "stdev": round(_stdev(speeds), 2) if speeds else None,
        }

    all_results = for_each_destination("gap", run_test, live_file=live_file)

    report = render_per_location_report(
        title_lines=[
            "INCREASING GAP DOWNLOAD TEST",
            f"{len(GAP_SCHEDULE)} × 10 MB  |  warmup: {GAP_WARMUP_S}s  |  gaps: {GAP_SCHEDULE}",
        ],
        all_results=all_results,
        columns=[("#", "run", 3), ("Gap(s)", "gap_before_s", 7), ("Speed (Mbit/s)", "speed_mbits", 15)],
        row_fields=lambda d: [f"{d['run']:>3}", f"{d['gap_before_s']:>7}", _col(d["speed_mbits"], 15)],
        include_summary=True,
    )
    save_results({"_report": report, "mode": "gap", "results": all_results}, "gap")
    disconnect_vpn()

import os
import time
from datetime import datetime, timezone
from pathlib import Path

from ..config import (
    BASELINE_LOCATION_ID,
    CF_DL_10MB,
    CF_DL_100MB,
    PAUSE_BETWEEN_RUNS_S,
    PAUSE_BETWEEN_LOCS_S,
)
from ..curl import probe_latency_and_colo, run_cf_download, run_cf_upload, create_upload_file
from ..log import log
from ..report import render_locations_report
from ..stats import flush_live, save_results
from ..vpn import get_destinations, vpn_connect, vpn_disconnect, disconnect_vpn


def run_baseline_single(upload_file: str, run_number: int, wait_s: int) -> dict:
    sample: dict = {
        "location_id": BASELINE_LOCATION_ID, "location": "No VPN",
        "run": run_number, "connect_time_s": None, "cf_colo": None,
        "latency_ms": None, "download_mbits": None,
        "download_100mb_mbits": None, "upload_mbits": None,
        "error": None, "timestamp": datetime.now(tz=timezone.utc).isoformat(),
    }
    log.info("── baseline run %d ──", run_number)
    sample["latency_ms"], sample["cf_colo"] = probe_latency_and_colo()
    time.sleep(wait_s)
    sample["download_mbits"] = run_cf_download(CF_DL_10MB, "10MB")
    time.sleep(wait_s)
    sample["download_100mb_mbits"] = run_cf_download(CF_DL_100MB, "100MB")
    time.sleep(wait_s)
    sample["upload_mbits"] = run_cf_upload(upload_file)
    return sample


def run_locations_single(dest: dict, upload_file: str, run: int,
                         warmup_s: int, wait_s: int) -> dict:
    loc_id = dest["id"]
    sample: dict = {
        "location_id": loc_id, "location": dest["location"],
        "run": run, "connect_time_s": None, "cf_colo": None,
        "latency_ms": None, "download_mbits": None,
        "download_100mb_mbits": None, "upload_mbits": None,
        "error": None, "timestamp": datetime.now(tz=timezone.utc).isoformat(),
    }
    log.info("── %s run %d ──", loc_id, run)
    ct = vpn_connect(dest)
    if ct is None:
        sample["error"] = "connect_failed"
        return sample
    sample["connect_time_s"] = ct
    log.info("Warmup %ds…", warmup_s)
    time.sleep(warmup_s)
    sample["latency_ms"], sample["cf_colo"] = probe_latency_and_colo()
    time.sleep(wait_s)
    sample["download_mbits"] = run_cf_download(CF_DL_10MB, "10MB")
    time.sleep(wait_s)
    sample["upload_mbits"] = run_cf_upload(upload_file)
    time.sleep(wait_s)
    vpn_disconnect(dest)
    return sample


def compute_locations_stats(samples: list[dict]) -> dict:
    loc_id = samples[0]["location_id"]
    is_bl = loc_id == BASELINE_LOCATION_ID
    connected = [s for s in samples if s["error"] is None]
    if is_bl:
        complete = [s for s in connected
                    if all(s.get(k) is not None for k in
                           ("latency_ms", "download_mbits",
                            "download_100mb_mbits", "upload_mbits"))]
    else:
        complete = [s for s in connected
                    if all(s.get(k) is not None for k in
                           ("connect_time_s", "latency_ms",
                            "download_mbits", "upload_mbits"))]
    colos = [s["cf_colo"] for s in complete if s.get("cf_colo")]
    return {
        "location_id": loc_id, "location": samples[0]["location"],
        "n_total": len(samples), "n_connected": len(connected),
        "n_complete": len(complete),
        "connect_times": [s["connect_time_s"] for s in complete if s["connect_time_s"] is not None],
        "latencies": [s["latency_ms"] for s in complete],
        "downloads": [s["download_mbits"] for s in complete],
        "downloads_100mb": [s.get("download_100mb_mbits") for s in complete
                            if s.get("download_100mb_mbits") is not None],
        "uploads": [s["upload_mbits"] for s in complete],
        "cf_colos_unique": sorted(set(colos), key=lambda c: -colos.count(c)),
    }


def _locations_live_payload(n_runs, bl, bl_stats, vpn_samples, vpn_stats):
    return {
        "mode": "locations", "n_runs": n_runs,
        "baseline": {"samples": bl, "stats": bl_stats},
        "vpn": {"samples": vpn_samples, "stats": vpn_stats},
    }


def cmd_locations(args) -> None:
    n_runs, warmup_s, wait_s = args.runs, args.warmup, args.wait
    live_file = Path(args.output) if args.output else None
    log.info("MODE: locations — %d runs, warmup=%ds, wait=%ds", n_runs, warmup_s, wait_s)

    destinations = get_destinations()
    if not destinations:
        log.error("No VPN destinations found.")
        import sys
        sys.exit(1)
    disconnect_vpn()
    time.sleep(2)
    upload_file = create_upload_file()

    try:
        bl: list[dict] = []
        for r in range(1, n_runs + 1):
            bl.append(run_baseline_single(upload_file, r, wait_s))
            bl_stats = compute_locations_stats(bl)
            flush_live(live_file, _locations_live_payload(n_runs, bl, bl_stats, [], []))
        time.sleep(PAUSE_BETWEEN_LOCS_S)

        vpn_samples: list[dict] = []
        for i, dest in enumerate(destinations, 1):
            log.info("\n=== Location %d/%d: %s ===", i, len(destinations), dest["id"])
            for r in range(1, n_runs + 1):
                vpn_samples.append(run_locations_single(dest, upload_file, r, warmup_s, wait_s))
                loc_order = list(dict.fromkeys(s["location_id"] for s in vpn_samples))
                vpn_stats = [compute_locations_stats(
                    [s for s in vpn_samples if s["location_id"] == lid])
                    for lid in loc_order]
                flush_live(live_file, _locations_live_payload(
                    n_runs, bl, bl_stats, vpn_samples, vpn_stats))
                if r < n_runs:
                    time.sleep(PAUSE_BETWEEN_RUNS_S)
            if i < len(destinations):
                time.sleep(PAUSE_BETWEEN_LOCS_S)

        report = render_locations_report(bl, vpn_samples, bl_stats, vpn_stats,
                                         n_runs, warmup_s, wait_s)
        save_results({
            "_report": report, "mode": "locations", "n_runs": n_runs,
            "baseline": {"samples": bl, "stats": bl_stats},
            "vpn": {"samples": vpn_samples, "stats": vpn_stats},
        }, "locations")
    finally:
        try: os.unlink(upload_file)
        except OSError: pass
        disconnect_vpn()

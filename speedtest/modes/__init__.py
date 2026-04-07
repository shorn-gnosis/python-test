import sys
import time
from pathlib import Path

from ..config import PAUSE_BETWEEN_LOCS_S
from ..curl import probe_latency_and_colo
from ..log import log
from ..stats import flush_live
from ..vpn import get_destinations, vpn_connect, vpn_disconnect, disconnect_vpn


def for_each_destination(mode_name: str, run_test, live_file: Path | None = None):
    """Iterate all VPN destinations: connect, probe, call run_test(), disconnect.

    *run_test(dest, ct, latency, colo)* performs the mode-specific work and
    returns a dict of extra fields to merge into the per-location result.
    """

    destinations = get_destinations()
    if not destinations:
        log.error("No VPN destinations found.")
        sys.exit(1)
    disconnect_vpn()
    time.sleep(2)

    all_results: list[dict] = []

    for di, dest in enumerate(destinations, 1):
        loc_id = dest["id"]
        log.info("\n=== [%s] Location %d/%d: %s ===", mode_name, di, len(destinations), loc_id)

        ct = vpn_connect(dest)
        if ct is None:
            all_results.append({"location_id": loc_id, "location": dest["location"],
                                "connect_time_s": None, "error": "connect_failed",
                                "cf_colo": None, "downloads": []})
            flush_live(live_file, {"mode": mode_name, "results": all_results})
            continue

        latency, colo = probe_latency_and_colo()
        extra = run_test(dest, ct, latency, colo)
        vpn_disconnect(dest)

        result = {
            "location_id": loc_id, "location": dest["location"],
            "connect_time_s": ct, "cf_colo": colo, "latency_ms": latency,
            "error": None,
        }
        result.update(extra)
        all_results.append(result)
        flush_live(live_file, {"mode": mode_name, "results": all_results})

        if di < len(destinations):
            time.sleep(PAUSE_BETWEEN_LOCS_S)

    return all_results

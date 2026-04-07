from datetime import datetime, timezone

from .config import LOG_FILE
from .stats import _col, _fmt_ms, _fmt_mbit


def render_locations_report(bl_samples, vpn_samples, bl_stats, vpn_stats,
                            n_runs, warmup_s, wait_s):
    now = datetime.now(tz=timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")
    L: list[str] = []

    L.append("=" * 90)
    L.append(f"  GNOSIS VPN SPEED TEST [locations]  —  {now}  ({n_runs} runs/location)")
    L.append(f"  Endpoint: Cloudflare anycast  |  DL: 10 MB  |  Baseline DL: +100 MB  |  UL: 10 MB")
    L.append(f"  Warmup: {warmup_s}s  |  wait: {wait_s}s  |  log: {LOG_FILE}")
    L.append("=" * 90)

    L.append("\nBASELINE (no VPN)")
    hdr = f"{'Run':>4}  {'PoP':>4}  {'Lat(ms)':>8}  {'DL 10MB':>9}  {'DL 100MB':>10}  {'UL':>8}  Status"
    L += ["─" * len(hdr), hdr, "─" * len(hdr)]
    for s in bl_samples:
        st = f"ERR:{s['error']}" if s["error"] else "ok"
        L.append(f"{s['run']:>4}  {_col(s.get('cf_colo'),4)}  {_col(s['latency_ms'],8,1)}"
                 f"  {_col(s['download_mbits'],9)}  {_col(s.get('download_100mb_mbits'),10)}"
                 f"  {_col(s['upload_mbits'],8)}  {st}")
    bs = bl_stats
    c = ",".join(bs["cf_colos_unique"]) or "N/A"
    L.append(f"\n  Summary ({bs['n_complete']}/{bs['n_total']}): PoP={c}  lat={_fmt_ms(bs['latencies'])}ms"
             f"  dl10={_fmt_mbit(bs['downloads'])}  dl100={_fmt_mbit(bs['downloads_100mb'])}"
             f"  ul={_fmt_mbit(bs['uploads'])} Mbit/s")

    L.append("\n\nVPN EXIT TESTS (Mbit/s)")
    vhdr = (f"{'Location':<14} {'City':<14} {'Run':>4}  {'Conn':>6}  {'Lat':>6}  {'PoP':>4}"
            f"  {'DL 10MB':>9}  {'UL':>8}  Status")
    L += ["─" * len(vhdr), vhdr, "─" * len(vhdr)]
    prev = None
    for s in vpn_samples:
        if prev and s["location_id"] != prev:
            L.append("")
        prev = s["location_id"]
        st = f"ERR:{s['error']}" if s["error"] else "ok"
        L.append(f"{s['location_id']:<14} {s['location']:<14} {s['run']:>4}"
                 f"  {_col(s['connect_time_s'],6,1)}  {_col(s['latency_ms'],6,0)}"
                 f"  {_col(s.get('cf_colo'),4)}  {_col(s['download_mbits'],9)}"
                 f"  {_col(s['upload_mbits'],8)}  {st}")

    L.append("\n\nVPN SUMMARY (mean ± stdev, complete runs)")
    shdr = (f"{'Location':<14} {'City':<14} {'ok':>3} {'PoP':>4}"
            f"  {'Conn(s)':>14}  {'Lat(ms)':>14}  {'DL 10MB':>16}  {'UL':>16}")
    L += [shdr, "─" * len(shdr)]
    for st in vpn_stats:
        c = ",".join(st["cf_colos_unique"]) or "?"
        L.append(f"{st['location_id']:<14} {st['location']:<14} {st['n_complete']:>3} {c:>4}"
                 f"  {_fmt_ms(st['connect_times']):>14}  {_fmt_ms(st['latencies']):>14}"
                 f"  {_fmt_mbit(st['downloads']):>16}  {_fmt_mbit(st['uploads']):>16}")
    L.append("\n" + "=" * 90)
    return "\n".join(L)


def render_per_location_report(title_lines: list[str], all_results: list[dict],
                               columns: list[tuple[str, str, int]],
                               row_fields, include_summary: bool = False) -> str:
    """Build a plain-text report for per-location download modes.

    *columns*: list of (header, dict_key, width) for the per-download table.
    *row_fields*: callable(download_dict) → list of formatted cell strings.
    """
    L: list[str] = []
    now = datetime.now(tz=timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")
    width = max(len(t) for t in title_lines) + 10
    L.append("=" * width)
    for t in title_lines:
        L.append(f"  {t}")
    L[-len(title_lines)] = f"  {title_lines[0]}  —  {now}"
    L.append("=" * width)

    for r in all_results:
        L.append(f"\n{r['location_id']} ({r['location']})  PoP={r.get('cf_colo','?')}"
                 f"  connect={r.get('connect_time_s','FAIL')}s"
                 f"  lat={r.get('latency_ms','?')}ms")
        if r["error"]:
            L.append(f"  ERROR: {r['error']}")
            continue
        hdr = "  " + "  ".join(f"{name:>{w}}" for name, _, w in columns)
        L += [hdr, "  " + "─" * (len(hdr) - 2)]
        for d in r["downloads"]:
            L.append("  " + "  ".join(row_fields(d)))
        if include_summary and r.get("mean") is not None:
            n = len([d for d in r["downloads"] if d["speed_mbits"] is not None])
            L.append(f"\n  mean ± stdev: {r['mean']} ± {r['stdev']} Mbit/s  (n={n})")

    L.append("\n" + "=" * width)
    return "\n".join(L)

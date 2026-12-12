from __future__ import annotations
import argparse
import html
from datetime import datetime, timezone
from pathlib import Path
from .history import get_dashboard_data

def _seconds(value):
    return f"{value:.3f}s" if value is not None else "—"

def build_dashboard(
    db_path: Path,
    output_path: Path,
    slow_threshold: float = 3.0,
) -> Path:
    data = get_dashboard_data(db_path, slow_threshold=slow_threshold)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    endpoint_rows, trend_cards = [], []
    for item in data["endpoints"]:
        endpoint_rows.append(
            "<tr>" + f"<td>{html.escape(item['name'])}</td><td class='url'>{html.escape(item['url'])}</td>"
            + f"<td>{item['total']}</td><td>{item['availability']:.1f}%</td>"
            + f"<td>{_seconds(item['average_latency'])}</td><td><b>{item['health_score']:.1f}/100</b></td>"
            + f"<td>{item['slow']}</td><td>{item['failed']}</td><td>{item['errors']}</td>"
            + f"<td>{html.escape(item['last_checked'])}</td></tr>"
        )
        samples=[p for p in item["trend"] if p["response_time_seconds"] is not None]
        if samples:
            vals=[float(p["response_time_seconds"]) for p in samples]
            maxval=max(max(vals),0.1)
            coords=[]
            for i,val in enumerate(vals):
                x=30+i*540/max(len(vals)-1,1); y=112-val/maxval*90
                coords.append(f"{x:.1f},{y:.1f}")
            circles="".join(f"<circle cx='{30+i*540/max(len(vals)-1,1):.1f}' cy='{112-v/maxval*90:.1f}' r='4'/>" for i,v in enumerate(vals))
            svg="<svg viewBox='0 0 600 140' role='img' aria-label='Response time trend'><line x1='30' y1='112' x2='570' y2='112' stroke='#cbd5e1'/><line x1='30' y1='22' x2='30' y2='112' stroke='#cbd5e1'/>"+f"<polyline points='{' '.join(coords)}' fill='none' stroke='#2457c5' stroke-width='3' stroke-linecap='round' stroke-linejoin='round'/>{circles}</svg>"
            trend_cards.append(f"<article class='trend-card'><h3>{html.escape(item['name'])}</h3><p class='muted'>{len(samples)} recorded samples · latest {_seconds(vals[-1])}</p>{svg}</article>")
        else:
            trend_cards.append(f"<article class='trend-card'><h3>{html.escape(item['name'])}</h3><p class='muted'>No successful timing samples yet.</p></article>")
    run_rows=[]
    for item in data["recent_runs"]:
        run_rows.append("<tr>"+f"<td>#{item['id']}</td><td>{html.escape(item['started_at_utc'])}</td><td>{item['total']}</td><td>{item['passed']}</td><td>{item['failed']}</td><td>{item['errors']}</td><td>{item['slow']}</td><td>{_seconds(item['average_latency_seconds'])}</td></tr>")
    if not endpoint_rows: endpoint_rows=["<tr><td colspan='10' class='empty'>No monitoring history yet.</td></tr>"]
    if not run_rows: run_rows=["<tr><td colspan='8' class='empty'>No runs recorded yet.</td></tr>"]
    if not trend_cards: trend_cards=["<p class='empty'>No endpoint history yet.</p>"]
    generated=datetime.now(timezone.utc).isoformat(timespec="seconds")
    document=f"""<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"><title>API Historical Intelligence Dashboard</title>
<style>
:root{{--bg:#f3f6fb;--ink:#172033;--muted:#64748b;--line:#e2e8f0;--blue:#2457c5}}
*{{box-sizing:border-box}}body{{margin:0;padding:30px;background:var(--bg);color:var(--ink);font-family:Segoe UI,Arial,sans-serif}}main{{max-width:1450px;margin:auto}}h1{{margin:0 0 7px;font-size:28px}}.muted{{color:var(--muted);font-size:13px}}
.cards{{display:grid;grid-template-columns:repeat(auto-fit,minmax(155px,1fr));gap:13px;margin:24px 0}}.card,.panel{{background:white;border:1px solid var(--line);border-radius:12px;box-shadow:0 2px 8px #0f172a0a}}.card{{padding:17px}}.label{{font-size:12px;color:var(--muted)}}.value{{font-size:25px;font-weight:700;margin-top:8px}}
.panel{{margin-top:18px;overflow:hidden}}.panel-title{{padding:17px 19px;border-bottom:1px solid var(--line);font-weight:700}}.table-wrap{{overflow-x:auto}}table{{width:100%;min-width:1000px;border-collapse:collapse}}th,td{{padding:12px 14px;text-align:left;vertical-align:top;border-bottom:1px solid var(--line);font-size:12px}}th{{background:#f8fafc;color:#475569;white-space:nowrap}}tbody tr:last-child td{{border-bottom:0}}.url{{overflow-wrap:anywhere;max-width:280px}}.empty{{color:var(--muted);text-align:center;padding:25px}}
.trend-grid{{display:grid;grid-template-columns:repeat(auto-fit,minmax(320px,1fr));gap:14px;padding:16px}}.trend-card{{border:1px solid var(--line);border-radius:10px;padding:14px;min-width:0}}.trend-card h3{{font-size:14px;margin:0 0 5px}}.trend-card svg{{width:100%;height:auto}}.trend-card circle{{fill:#2457c5}}
.note{{margin-top:18px;padding:14px 16px;background:#eef4ff;border-radius:9px;color:#334155;font-size:12px;line-height:1.6}}footer{{margin-top:18px;color:var(--muted);font-size:11px}}@media(max-width:700px){{body{{padding:15px}}h1{{font-size:22px}}}}@media print{{body{{padding:0;background:white}}.card,.panel{{box-shadow:none}}}}
</style></head><body><main><h1>API Historical Intelligence Dashboard</h1><p class="muted">Generated {html.escape(generated)} UTC · Data source: local SQLite history</p>
<section class="cards">
<div class="card"><div class="label">Monitoring runs</div><div class="value">{data['run_count']}</div></div><div class="card"><div class="label">Endpoint checks</div><div class="value">{data['check_count']}</div></div>
<div class="card"><div class="label">Availability</div><div class="value">{data['availability']:.1f}%</div></div><div class="card"><div class="label">Passed checks</div><div class="value">{data['passed']}</div></div>
<div class="card"><div class="label">Failed checks</div><div class="value">{data['failed']}</div></div><div class="card"><div class="label">Network errors</div><div class="value">{data['errors']}</div></div>
<div class="card"><div class="label">Slow responses</div><div class="value">{data['slow']}</div></div><div class="card"><div class="label">Average latency</div><div class="value">{_seconds(data['average_latency'])}</div></div></section>
<section class="panel"><div class="panel-title">Endpoint reliability and health score</div><div class="table-wrap"><table><thead><tr><th>Endpoint</th><th>URL</th><th>Checks</th><th>Availability</th><th>Avg latency</th><th>Health score</th><th>Slow</th><th>Failed</th><th>Errors</th><th>Last checked (UTC)</th></tr></thead><tbody>{''.join(endpoint_rows)}</tbody></table></div></section>
<section class="panel"><div class="panel-title">Response-time trends</div><div class="trend-grid">{''.join(trend_cards)}</div></section>
<section class="panel"><div class="panel-title">Recent monitoring runs</div><div class="table-wrap"><table><thead><tr><th>Run</th><th>Started (UTC)</th><th>Checks</th><th>Passed</th><th>Failed</th><th>Errors</th><th>Slow</th><th>Avg latency</th></tr></thead><tbody>{''.join(run_rows)}</tbody></table></div></section>
<div class="note"><strong>Metric definitions:</strong> Availability is the percentage of checks returning the configured expected HTTP status. Health score is a directional indicator: 70% observed availability + 30% latency score, where latency score is capped at 100 and scales against the {slow_threshold:.3f}-second threshold. It is not an industry-standard rating, SLA, or guarantee. Trend charts show up to 20 recent timing samples per endpoint.</div><footer>Local portfolio dashboard · Historical data stored in {html.escape(str(db_path))}</footer></main></body></html>"""
    output_path.write_text(document,encoding="utf-8")
    return output_path

def main() -> int:
    parser=argparse.ArgumentParser(description="Build the historical API monitoring dashboard.")
    parser.add_argument("--db",type=Path,default=Path("reports/history.sqlite3"))
    parser.add_argument("--output",type=Path,default=Path("reports/dashboard.html"))
    parser.add_argument(
        "--slow-threshold",
        type=float,
        default=3.0,
        help="Latency threshold in seconds used for dashboard health scoring.",
    )
    args=parser.parse_args()

    if args.slow_threshold < 0:
        parser.error("--slow-threshold cannot be negative")

    path=build_dashboard(
        args.db,
        args.output,
        slow_threshold=args.slow_threshold,
    )
    data=get_dashboard_data(
        args.db,
        slow_threshold=args.slow_threshold,
    )
    print(f"Dashboard: {path}")
    print(f"Runs: {data['run_count']} | Checks: {data['check_count']} | Availability: {data['availability']:.1f}%")
    return 0
if __name__=="__main__": raise SystemExit(main())

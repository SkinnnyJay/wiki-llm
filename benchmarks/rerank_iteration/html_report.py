"""Self-contained HTML chart of a rerank sweep."""

from __future__ import annotations

import json
from datetime import datetime, timezone
from typing import Any

from benchmarks.keys import FAILURES, RECALL_AT_5, SUMMARY

_STYLE = """\
body { font-family: system-ui, sans-serif; margin: 1rem; max-width: 1200px; }
canvas { max-height: 400px; }
table { border-collapse: collapse; width: 100%; font-size: 12px; }
td, th { border: 1px solid #ccc; padding: 4px; }
tr.best { background: #e8f5e9; }
code { font-size: 11px; word-break: break-all; }
"""

_CHART_SCRIPT = """\
new Chart(document.getElementById('c1'), {
  type: 'line',
  data: { labels: L, datasets: [{ label: 'recall_at_5', data: R5, borderColor: '#1565c0' }] },
  options: { plugins: { title: { display: true, text: 'Recall@5' } } }
});
new Chart(document.getElementById('c2'), {
  type: 'line',
  data: { labels: L, datasets: [{ label: 'failures', data: F, borderColor: '#c62828' }] },
  options: { plugins: { title: { display: true, text: 'Failures' } } }
});
const tb = document.querySelector('#tbl tbody');
ROWS.forEach((r, i) => {
  const tr = document.createElement('tr');
  if (r.best_so_far) tr.className = 'best';
  const s = r.summary || {};
  const t = document.createElement('td'); t.textContent = String(i);
  const t1 = document.createElement('td'); t1.textContent = String(s.recall_at_5 ?? '');
  const t2 = document.createElement('td'); t2.textContent = String(s.failures ?? '');
  const t3 = document.createElement('td'); t3.textContent = String(s.elapsed_s ?? '');
  const t4 = document.createElement('td'); t4.textContent = r.best_so_far ? 'yes' : '';
  const t5 = document.createElement('td');
  const code = document.createElement('code'); code.textContent = JSON.stringify(r.trial || \
{}).slice(0, 400);
  t5.appendChild(code);
  tr.appendChild(t); tr.appendChild(t1); tr.appendChild(t2); tr.appendChild(t3); \
tr.appendChild(t4); tr.appendChild(t5);
  tb.appendChild(tr);
});
"""


def _html_report(rows: list[dict[str, Any]], best: dict[str, Any] | None) -> str:
    lab = json.dumps([r.get("iteration", i) for i, r in enumerate(rows)])
    r5 = json.dumps([float(r.get(SUMMARY, {}).get(RECALL_AT_5, 0)) for r in rows])
    fl = json.dumps([int(r.get(SUMMARY, {}).get(FAILURES, 0)) for r in rows])
    best_line = ""
    if best:
        best_line = (
            f"<p><strong>Best</strong>: R@5={best.get(RECALL_AT_5)} \
failures={best.get(FAILURES)} "
            f"<code>{json.dumps(best.get('trial', {}))}</code></p>"
        )
    rows_json = json.dumps(rows, default=str)
    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8"/>
<title>LME rerank iterations</title>
<script src="https://cdn.jsdelivr.net/npm/chart.js@4.4.1/dist/chart.umd.min.js"></script>
<style>
{_STYLE}</style>
</head>
<body>
<h1>LME rerank iterations</h1>
<p>{datetime.now(timezone.utc).isoformat()}</p>
{best_line}
<canvas id="c1"></canvas>
<canvas id="c2"></canvas>
<h2>Runs</h2>
<table id="tbl"><thead><tr>\
<th>#</th><th>R@5</th><th>fail</th><th>elapsed_s</th><th>best_row</th><th>trial</th></tr>\
</thead><tbody></tbody></table>
<script>
const ROWS = {rows_json};
const L = {lab}, R5 = {r5}, F = {fl};
{_CHART_SCRIPT}</script>
</body>
</html>
"""

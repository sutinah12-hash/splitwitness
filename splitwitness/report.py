"""Render the same evidence as terminal text, JSON or a portable HTML report."""

from __future__ import annotations

from html import escape
from importlib.resources import files
from urllib.parse import urlsplit


LABEL = {"key": "Exact key", "text": "Text overlap", "group": "Shared group", "time": "Time boundary"}
MEANING = {
    "key": "All selected key fields match one training record after edge whitespace is removed.",
    "text": "At least one training record meets the configured Jaccard threshold.",
    "group": "The same nonempty group identifier appears in both splits.",
    "time": "The evaluation timestamp is at or before the latest training timestamp.",
}


def evidence(check: str, witness: dict) -> str:
    if check == "key":
        return "Same selected key values"
    if check == "group":
        return "Same group identifier"
    if check == "text":
        return f"{witness['shared']}/{witness['union']} shared tokens (Jaccard {witness['shared'] / witness['union']:.3f})"
    micros = witness["training_lead_us"]
    if not micros:
        return "Training and evaluation timestamps are equal"
    for unit, divisor in (("days", 86400000000), ("hours", 3600000000), ("seconds", 1000000)):
        if micros >= divisor and micros % divisor == 0:
            n = micros // divisor
            return f"Training is {n:,} {unit if n != 1 else unit[:-1]} later"
    return f"Training is {micros:,} microseconds later"


def console_summary(report: dict) -> str:
    out = [f"SplitWitness | {report['flagged_rows']}/{report['test_rows']} evaluation rows flagged"
           f" | {report['train_rows']} training rows"]
    for check in report["checks"]:
        out.append(f"  {LABEL[check['id']]:<15} {check['flagged_rows']:>5} flagged"
                   f"   ({check['train_eligible']} train / {check['test_eligible']} evaluation eligible)")
        if check["witnesses"]:
            w = check["witnesses"][0]
            out.append(f"    eval #{w['test_row']} -> train #{w['train_row']}  {evidence(check['id'], w)}")
    if not report["coverage_complete"]:
        out.append("Coverage is incomplete. Inspect eligible row counts before interpreting a clear result.")
    return "\n".join(out)


def render_html(report: dict, *, demo: bool = False) -> str:
    esc = lambda s: escape(str(s), quote=True)
    assets = files("splitwitness").joinpath("assets")
    css = assets.joinpath("report.css").read_text(encoding="utf-8")
    script = assets.joinpath("report.js").read_text(encoding="utf-8")
    train, test, flagged = (report[k] for k in ("train_rows", "test_rows", "flagged_rows"))
    cards, rows, coverage, settings = [], [], [], []
    p = report["policy"]
    columns = {"key": ", ".join(p["keys"]), "text": p["text"], "group": p["group"], "time": p["time"]}
    for check in report["checks"]:
        key, count = check["id"], check["flagged_rows"]
        label = LABEL[key]
        cards.append(f'<button type="button" class="rule" data-choice="{key}" aria-pressed="false" '
                     f'aria-label="Filter {label} witnesses"><span>{label}</span><b>{count:,}</b></button>')
        coverage.append(f"<tr><th>{label}</th><td>{check['train_eligible']:,} / {train:,}</td>"
                        f"<td>{check['test_eligible']:,} / {test:,}</td></tr>")
        setting = esc(columns[key])
        if key == "text":
            setting += f' · {esc(p["unit"])} tokens · threshold {esc(p["threshold"])}'
        settings.append(f"<li><strong>{label}</strong> <code>{setting}</code><br>{MEANING[key]}</li>")
        for w in check["witnesses"]:
            rows.append((w["test_row"], key, f'<tr data-rule="{key}"><td class="num">#{w["test_row"]:,}</td>'
                         f'<td class="num">#{w["train_row"]:,}</td><td>{label}</td>'
                         f'<td>{esc(evidence(key, w))}</td></tr>'))
    rows.sort(key=lambda r: r[0])
    displayed = len(rows)
    total = sum(c["flagged_rows"] for c in report["checks"])
    if flagged:
        noun = "row" if test == 1 else "rows"
        verb = "needs" if flagged == 1 else "need"
        title = f'{flagged:,} of {test:,} evaluation {noun} {verb} review'
    elif report["coverage_complete"]:
        title = "No configured check flagged a row"
    else:
        title = "No findings in comparable records"
    eyebrow = "Example split report" if demo else "Evaluation split report"
    if "source" in report:
        source = report["source"]
        address = urlsplit(source["url"])
        if address.scheme != "https" or not address.netloc:
            raise ValueError("Report source must be an absolute HTTPS URL.")
        eyebrow = f'<a href="{esc(source["url"])}">{esc(source["name"])}</a> · evaluation split'
    coverage_note = "" if report["coverage_complete"] else (
        '<p class="notice">Coverage is incomplete. Some records or splits had no usable value for a selected check.</p>')
    search = report["search"]
    work = ""
    if search is not None:
        work = (f'<p>Text search verified <strong>{search["verified_pairs"]:,}</strong> of '
                f'{search["possible_pairs"]:,} possible pairs across {search["distinct_training_sets"]:,} '
                'distinct training token sets and the eligible evaluation rows. Each reported similarity is exact.</p>')
    sample = ('<section class="reproduce"><h2>Reproduce this example</h2>'
              '<p>These are synthetic support tickets. Evaluation record 2 adds one word to training record 2. '
              'Record 5 crosses both the group and time boundaries.</p>'
              '<code>python -m splitwitness demo --out report.html</code>'
              '<p><a href="https://github.com/sutinah12-hash/splitwitness/tree/main/splitwitness/sample">View both input CSVs</a></p>'
              '</section>') if demo else ""
    no_rows = ("No witnesses matched this filter." if displayed else
               ("The evidence limit is zero. Counts still include every flagged record." if flagged else
                "The selected checks produced no witnesses."))
    return f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'; script-src 'unsafe-inline'; img-src data:; connect-src 'none'; form-action 'none'; base-uri 'none'">
<link rel="icon" href="data:,"><title>SplitWitness · Evaluation split report</title><style>{css}</style></head>
<body><header><div class="wrap top"><strong><i class="logo" aria-hidden="true"></i> SplitWitness</strong>
<a href="https://github.com/sutinah12-hash/splitwitness">GitHub ↗</a></div></header>
<main class="wrap"><section class="overview"><p class="eyebrow">{eyebrow}</p>
<h1>{title}</h1><p class="intro">Each finding points back to a training record. Review the pair against your evaluation design.</p>
<p class="counts">{train:,} training records <span> / </span> {test:,} evaluation records</p>{coverage_note}</section>
<section aria-label="Flagged evaluation rows per check"><div class="rules">{''.join(cards)}</div>
<p class="hint">A record can trigger several checks. The headline counts each evaluation record once.</p></section>
<section class="evidence"><div class="heading"><h2>Witness pairs</h2><button type="button" class="all" data-choice="all" aria-pressed="true">All checks</button></div>
<p class="hint">Record numbers start at 1 after the header. A quoted multiline field belongs to one record.</p>
<div class="table-wrap"><table><thead><tr><th scope="col">Evaluation</th><th scope="col">Training</th><th scope="col">Check</th><th scope="col">Evidence</th></tr></thead>
<tbody>{''.join(r[2] for r in rows)}</tbody></table></div>
<p id="empty" class="hint" {('hidden' if displayed else '')}>{no_rows}</p>
<p class="hint" id="retained" aria-live="polite">{displayed:,} visible · {displayed:,} retained of {total:,} rule hits</p></section>
<details class="methods"><summary>Coverage and policy</summary>
<div class="table-wrap"><table><thead><tr><th>Check</th><th>Eligible training</th><th>Eligible evaluation</th></tr></thead><tbody>{''.join(coverage)}</tbody></table></div>
<ul>{''.join(settings)}</ul>{work}<p>Each check keeps its first {report['witness_limit']:,} witnesses in evaluation order.
Row contents and group values stay out of the report. A signal is a reason to inspect the split.</p></details>
{sample}</main><script>{script}</script></body></html>"""

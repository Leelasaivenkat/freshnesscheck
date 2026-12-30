# FreshnessCheck

**Don’t silently reconcile yesterday’s numbers with today’s decisions.**

A small offline data-quality gate for analysts, operations teams and downstream automation. It reconciles comparable changing facts from timestamped CSV extracts, applies **source-specific freshness limits**, quarantines disagreement and emits an auditable report rather than guessing a value. No API key, account, scraping, live financial feed or external service.

**[Open the live FreshnessCheck review desk](https://leelasaivenkat.github.io/freshnesscheck/)** (free static site, no login).

**Try offline in a browser (phone or laptop):** open [freshnesscheck.html](freshnesscheck.html), or serve the project locally with `python -m http.server 8000` and open `http://localhost:8000`. On phone, a browser-capable static HTTPS host is recommended because some file previews do not run local JavaScript. Choose **Load example data → Check data now**, review facts, then export JSON or HTML; or choose your own local CSV files and configuration. Nothing is sent to a server.

**Actual CLI walkthrough:** [watch the captioned MP4](docs/demo.mp4) (earlier test snapshot: 43 tests; final suite below includes four additional edge cases).

![Actual synthetic reconciliation report preview](docs/overview.png)

## Why this is useful
Imagine an operations analyst comparing the monthly service price shown in a storefront feed, an overnight catalogue and a partner export. A value copied into a new file today may still describe an older observation. A recent timestamp is not enough to establish agreement: sources may use different units, disagree, report the same observation twice, or fail to provide data at all. A downstream dashboard should not quietly average incompatible or unverified claims.

This is a practical, deliberately narrow problem. The [Canada School of Public Service's data quality article (14 Dec 2026)](https://www.csps-efpc.gc.ca/tools/articles/data-house-eng.aspx) discusses conflicting reports and the difficulty of identifying current data; it links poor data quality with unreliable work. The [UK Government Functional Standard GovS 005: Digital, §7.4.1 (updated 1 Oct 2026)](https://www.gov.uk/government/publications/government-functional-standard-govs-005-digital/government-functional-standard-govs-005-digital-html) treats timeliness, consistency, validity, uniqueness and completeness as measurable data quality dimensions and calls for thresholds suited to the intended use. FreshnessCheck is **not** a government implementation or certification. These sources explain the problem; the tool is a small independently developed demonstration of one gate.

## Run in two minutes

Requires Python 3.10+; no third-party packages for the CLI or HTML report. From the extracted project folder:

```sh
python -m freshnesscheck --config examples/config.json --input examples/storefront.csv --input examples/catalogue.csv --input examples/partner.csv --as-of 2026-12-30T12:00:00Z --output out/report.json --html out/report.html
python -m unittest discover -s tests -v
```

On macOS/Linux use `python3` if needed; Windows may use `py -3`. The first command intentionally returns **exit code 2** because the fixture includes held cases. Open `out/report.html` in any browser; this is a static report generated from actual results, not a live service. The JSON includes every input row, the original strings, source-file SHA-256, line number, normalized timestamps, thresholds and explanatory decisions. Existing output files are protected unless you explicitly provide `--replace`.

### Actual synthetic fixture result
As of `2026-12-30T12:00:00Z` (an explicit, reproducible clock; **not live prices**):

| Fact | Fresh source IDs | Decision | Derived value / reason |
|---|---:|---|---|
| PLAN-A monthly_price | 3 | Accepted | $18.01/month median; $0.02 spread ≤ $0.05 tolerance |
| PLAN-B monthly_price | 2 | Disagreement | Withheld; $34.00 vs $39.50 |
| PLAN-C delivery_days | 1 | Insufficient | Withheld; stale catalogue despite recent retrieval |
| PLAN-D monthly_price | 1 | Insufficient | Withheld; storefront conflicting latest records and stale partner |
| PLAN-E monthly_price | 2 | Accepted | $25.00/month; offset normalized, repeated catalogue row counted once |
| PLAN-F delivery_days | 0 | Insufficient | Withheld; missing observations |

**2 accepted · 1 disagreement · 3 insufficient · 15 audited rows.** Checked-in [example HTML](docs/demo-report.html), [JSON](docs/demo-report.json), [actual run log](docs/demo-run.txt) and [test evidence](docs/test-results.txt) are reproducible. All fixtures are fictional; no customer/vendor/financial-market data. A median is a derived arithmetic summary, not a current offer, pricing recommendation or financial advice.

## Browser review desk

The responsive standalone `freshnesscheck.html` (identical `index.html` supports static hosting) runs the independent JavaScript reconciliation engine entirely on-device, including local SHA-256, CSV parsing, precise BigInt decimal arithmetic and UTC normalization. It includes sample data and file import, editable configuration/as-of clock, filterable fact cards, freshness age bars, excluded sources and full row audit, plus JSON/HTML report downloads. Input changes clear stale results. No frameworks, external scripts, network requests or account. It accepts canonical ISO-8601 timestamps with seconds, optional 1–6 fractional digits and explicit `Z` or `±HH:MM`; unusual Python-accepted ISO forms are outside the browser subset. Browser imports are capped at 20 files / 20 MiB total and config 1 MiB. Source files are hashed exactly; browser config hash covers the actual editable config text.

Run browser engine checks with `node tests/test_browser.cjs` (Node 18+). The actual complete JSON report on the embedded fixture matches the Python report exactly, and the standalone UI scripts are executed in a DOM interaction shim (sample, file/config import, run, filter, downloads, error, async import invalidation). Actual desktop Chrome on the deployed site verified the sample, filtering, and real JSON/HTML download; the downloaded JSON matched the Python report exactly. Responsive CSS is implemented. The dedicated hosted Playwright test covers desktop and 390×844 mobile-emulated viewports, import, filtering, export, and horizontal overflow; check the latest GitHub Actions result. Mobile emulation is not a physical-phone test.

To regenerate the standalone HTML, run `python web/build_browser.py` then copy `freshnesscheck.html` to `index.html` if deploying the static page. The overview PNG is reproducible using optional Pillow: `python docs/render_overview.py`. Core CLI and browser require no installed third-party libraries.

## Design

```text
CSV files → strict schema + file hash → UTC + Decimal validation
         → source/fact history → latest observation → duplicate/conflict check
         → source freshness limit → comparable distinct source IDs
         → configured tolerance & minimum sources → accepted or withheld
         → JSON evidence + human-readable offline HTML
```

| Input | Required meaning |
|---|---|
| `source_id` | Exact configured identifier; each ID contributes at most one vote per fact |
| `entity`, `metric` | Configured fact key; expected facts with zero rows still appear |
| `value`, `unit` | Finite decimal; exact matching unit required, no silent currency/unit conversion |
| `observed_at` | When the source actually measured or reported the fact, ISO-8601 with explicit offset |
| `retrieved_at` | When the extract was obtained; cannot precede observation or exceed explicit decision clock |

Configuration: each source has a human label and integer `max_age_minutes`; each expected fact defines its entity, metric, unit, `tolerance` as a decimal string, and `min_sources` (at least two configured source IDs). Tolerances are absolute differences in the defined unit. Exact threshold boundaries are accepted. If a source has malformed or incomparable input for a fact, its entire vote is withheld conservatively; malformed input for unknown groups is still audited and causes an overall held result. For valid source history, only the most recent observation is considered, and conflicting values at its same timestamp prevent falling back to an older value. Identical latest values are counted once. A recent retrieval never refreshes an old observation.

The report emits a derived median only when enough distinct fresh comparable IDs agree within the maximum spread tolerance. “Strong” agreement means three or more qualifying source IDs, all within half of their permitted age; “qualified” is otherwise a passing agreement check. These are **deterministic labels only**, not statistical confidence, evidence of source independence, verification of real-world truth or authority. Agreement may still be wrong if sources share upstream errors. For that reason the report exposes each source and original data, and does not auto-publish or modify downstream systems.

Exit codes: `0` all expected facts accepted and no serious validation flags, `2` one or more facts/rows held (report still written; a downstream job should review), `1` operational/configuration/input errors (no successful check). JSON and HTML are individually written atomically, not one multi-file transaction. A failed second write can leave the first report intact; use distinct paths and check exit status.

## Verification

```sh
python -m unittest discover -s tests -v
```

The **47 Python checks** and **25 browser engine/UI-shim checks** cover UTC normalization, explicit DST offsets, naive/future/invalid/missing data, source-specific freshness boundaries, retrieval vs observation age, duplicate source rows/files and latest same-timestamp conflicts, stale-fallback prevention, decimal precision, tolerance boundaries, unit mismatch, missing configured facts, stable provenance, escaped HTML, CLI execution and overwrite protection. Local Python 3.12 test results are included. GitHub Actions matrix configuration supports Python 3.10/3.12 across Linux/macOS/Windows and a Node browser-engine job; the initial [hosted test run](https://github.com/Leelasaivenkat/freshnesscheck/actions/runs/52747587125) completed successfully. A dedicated Playwright actual-browser job was added subsequently; check its latest result. HTML generation, escaping, UI interaction logic and deployed desktop browser behavior are tested.

## Scope and limitations

- Static local CSV snapshot and explicit as-of only; no automatic refresh, data API integrations, source authentication, distributed scheduling, or service deployment.
- Source identity is supplied by the operator, not cryptographically verified. Review and secure the input acquisition process separately.
- No implicit unit conversion, entity matching, financial execution or price prediction. JSON stores raw inputs: use appropriate access controls and never publicly share sensitive reports.
- A valid independent source may still disagree with another valid source; the tool withholds the derived value rather than choosing a winner. Humans must investigate.
- Intended as a self-initiated, AI-assisted portfolio project with synthetic examples and test evidence. Not client work or production deployment. No claim of external use or adoption.

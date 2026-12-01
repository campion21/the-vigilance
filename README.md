# The Vigilance

A static, cross-referenced field guide to on-chain attribution and monitoring,
with a deliberately partial Bitcoin UTXO map. The site is generated with the
Python standard library and published directly from the repository root for
[campion21/the-vigilance](https://github.com/campion21/the-vigilance) on GitHub
Pages (`/`). There are no third-party runtime dependencies, build Actions,
accounts, API keys or paid services.

The unrelated [Domain Scout project](./projects/domain-scout/) is preserved.
The former catalogue URL `projects/onchain-tracing/index.html` redirects to the
new tools directory.

## Build and preview

```bash
python3 build.py
python3 build.py --check
python3 -m http.server 8000
# Open http://localhost:8000/
```

`build.py` reads `data/*.json`, renders every HTML page, checks cross-references,
and prunes only stale generated `tools/*.html` and `playbooks/*.html` pages.
`--check` additionally verifies generated internal files and anchors. Commit or
publish the generated root HTML together with `assets/`; GitHub Pages does not
run Python. All internal links are relative, so the site also works from a
subdirectory, although the configured project path is `/`.

No JavaScript is needed for navigation or page content. JavaScript adds tool and
glossary filters, the local address-tag lookup, and the explicitly requested
UTXO/chain-tip controls. Mobile navigation is always visible as a wrapping grid;
it does not depend on a scripted menu.

## What is here

- **Home and Start here** — the investigation loop, task-based entry points, and
  direct links into the UTXO view.
- **Tools** — 33 real tools with usage steps, conservative chain coverage,
  limitations, an access-model label (not a price quote), the exact evidence
  consulted, and reverse links to playbooks, heuristics and learning paths.
- **Methodology** — 11 heuristics with failure modes and source links, plus a
  four-level confidence scale and a report template.
- **Playbooks and learning paths** — repeatable monitoring and investigation
  workflows linked to tools and library sources.
- **Library, glossary and matrix** — 29 provenance-noted sources, 32 terms, and
  a tool-by-stage cross-reference.
- **Bitcoin UTXO map** — the pinned historical size distribution, a local
  eight-address tag snapshot, an on-request creation-height feed, and a separate
  optional chain-tip check.

## Data maintenance

### Catalogue and editorial data

| File | Maintains |
|---|---|
| `data/categories.json` | Tool category IDs, labels and descriptions. |
| `data/tools.json` | Tool records and evidence. |
| `data/sources.json` | Library entries and provenance notes. |
| `data/heuristics.json` | Heuristic semantics, strength, tools and sources. |
| `data/playbooks.json` | Monitoring questions, signals, steps, data, false alarms and reporting. |
| `data/paths.json` | Ordered learning steps, tools, sources and exercises. |
| `data/start.json` | Task-based homepage/start-page routing. |
| `data/methodology.json` | Principles, workflow, confidence language and report template. |
| `data/glossary.json` | Definitions used across the guide. |
| `data/utxo.json` | Pinned historical table, feed configuration and distinctions. |
| `data/tags.json` | Generated, pinned GraphSense tag snapshot; do not hand-edit. |

A tool record needs `name`, `category`, `url`, `evidence_url`, `best_for`,
`chains`, `stages`, `cost`, `how_to_use`, `limitations`, and `status_note`.
Allowed stages are `observe`, `trace`, `attribute`, `validate`, `monitor`, and
`analyze`. Allowed costs are `free`, `freemium`, `paid`, and `open-source`.
`related` and `sources` entries must name existing tools and library sources.
Unknown names, duplicate slugs, missing evidence, bad categories and broken
internal links fail the build.

Before changing a tool claim, open the provider's primary documentation and
record exactly what it supports in `status_note`. Do not replace a specific
verification note with “all tools verified.” Do not assert a price unless it is
currently verified; the access-model badge is not a quote. Remove or rename
obsolete products rather than carrying stale claims forward. Commercial
capabilities in this catalogue were checked against public primary sources, not
authenticated product trials.

### Historical UTXO table

`data/utxo.json` is pinned to the mempool research
[UTXO Set Report](https://research.mempool.space/utxo-set-report/) at **block
892385, 2025-04-14**, with **173,190,861** outputs. Counts and whole-BTC values
come from its published size table. The builder checks that the bin counts sum
to the published total and refuses a different block/date. The table is always
labeled historical. Do not relabel it current, add a live badge to it, infer
more precise bin edges, or sum rounded BTC values as exact values.

A direct request to the report URL timed out in this environment. The table was
transcribed from the source evidence supplied with the task and cross-checked
against an indexed excerpt of the same report; the primary link remains on the
page. This is a retrieval limitation, not a claim that the source was re-fetched
successfully.

### GraphSense tag snapshot

The lookup is intentionally local and partial. It has **eight** Bitcoin address
tags from three GraphSense Public TagPacks, pinned to commit
`507756d2a8ad0a60d148ee2fe56bf559a747f250`. The selected Bitfinex, KuCoin and
Internet Archive addresses were found in their cited primary disclosures on
2026-12-01. The generated JSON retains the claim source, TagPack `lastmod`,
category, confidence, cluster-definer flag, pinned pack URL, file SHA-256 and a
conflict flag.

Regenerate only after reviewing the upstream packs and their primary sources:

```bash
python3 tools/build_tag_snapshot.py --checked-on YYYY-MM-DD
python3 tools/build_tag_snapshot.py --check --offline --checked-on YYYY-MM-DD
```

The script uses only the standard library and caches pinned source files under
`/tmp/opencode/graphsense-tagpacks` by default. `--offline` requires those cached
files. `--check` recomputes the snapshot while preserving its generation
timestamp; use the same `--checked-on` value as the committed data when testing
reproducibility. The simple YAML reader supports the flat scalar/list shape of
the selected packs, not arbitrary YAML. To change `SELECTION` or the pinned
commit, re-check every primary URL and address first. A no-match means absent
from this snapshot, never unowned or unsanctioned. OFAC is linked separately and
is **not** joined into this lookup.

### Bitview and chain-tip feeds

The UTXO button requests
[`https://bitview.space/api/utxo-set`](https://bitview.space/api/utxo-set) only
after a click. The response is approximately 12.6 MB and is grouped by the
block height that created each still-unspent output. It has **no denomination
buckets, individual outpoints, addresses or labels**. The page:

- displays the reported height, hash, source date, count and BTC supply;
- validates the complete shape, array lengths, numeric domains and totals;
- derives at most eight largest creation-height rows;
- caps streamed responses at 25 MB and times out after 120 seconds;
- caches only small aggregate fields in `localStorage` for 900 seconds;
- never auto-polls, and an explicit refresh always makes a new request;
- shows loading, cache, failure and freshness states without inventing values.

The separate chain-tip button requests
[`https://mempool.space/api/blocks/tip/height`](https://mempool.space/api/blocks/tip/height).
Its height can differ from the UTXO snapshot and never updates the historical or
creation-height tables. Both services are third parties and can rate-limit,
fail, change schemas or block cross-origin requests. Requests reveal the
visitor's IP address and interest to the provider and its network provider.
Privacy and terms are linked next to the controls.

Data attribution: **Bitview (bitview.space), CC BY 4.0**. The page displays
reported fields and derived creation-height rows; those are changes from the
original response. See [THIRD_PARTY_NOTICES.md](./THIRD_PARTY_NOTICES.md).

## Validation

No installs are required:

```bash
python3 build.py --check
python3 -m unittest discover -s tests -v
node --check assets/app.js
node --check assets/utxo.js
node --test tests/test_utxo.js
git diff --check
```

A real-browser smoke test was also performed against a local preview, including
an actual Bitview response. Browser tests are manual; there is no automated
browser-smoke script in this repository.

## Limitations

- This is **not a complete current UTXO ownership map**. A genuine complete map
  needs an independently produced chain-state snapshot (for example Bitcoin Core
  `dumptxoutset`), a value index, connect/disconnect handling, a label join and
  backend hosting. None is provisioned here.
- The historical report is aggregate-only and does not contain live UTXO rows,
  addresses, labels or ownership. The live feed is aggregate-by-creation-height
  only. Their populations and rounding are not assumed identical.
- Address balances, individual outputs, wallet/entity holdings, serialized bytes
  and dollar value are different measures. The page does not convert BTC to USD
  or infer private identities.
- The eight-tag snapshot is not a coverage estimate and is not joined to either
  aggregate. Labels are provenance-bearing claims, not ownership proof. OFAC
  status is not included.
- Public tool documentation is not authenticated product testing. Features,
  chains, limits, availability and pricing can change. No SLA or completeness
  guarantee is implied.
- Public mempools and APIs are partial views. Reorganizations, missed events,
  stale labels and provider outages remain the investigator's responsibility.
- No complete per-output database, paid backend, private identity collection or
  production monitoring service is included.

## License

Original content is CC0. Third-party data and marks retain their own terms; see
[THIRD_PARTY_NOTICES.md](./THIRD_PARTY_NOTICES.md).

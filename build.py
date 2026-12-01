#!/usr/bin/env python3
"""Static site generator for The Vigilance.

Reads structured data from ./data and writes plain HTML pages that GitHub Pages
serves directly from the repository root. No third-party dependencies.

    python3 build.py          # build
    python3 build.py --check  # build, then validate every cross-reference and internal link

Cross-references are by tool/source *name*; an unknown name fails the build so the
catalogue can never silently link to something that does not exist.
"""
from __future__ import annotations

import html
import json
import re
import sys
from collections import defaultdict
from html.parser import HTMLParser
from pathlib import Path

ROOT = Path(__file__).resolve().parent
DATA = ROOT / "data"
UPDATED = "December 2026"

STAGES = [
    ("observe", "Observe", "Look up an address or transaction and read what actually happened."),
    ("trace", "Trace", "Follow value hop-by-hop, across contracts, chains and bridges."),
    ("attribute", "Attribute", "Connect addresses to each other and to real-world entities."),
    ("validate", "Validate", "Corroborate links, score confidence, rule out false positives."),
    ("monitor", "Monitor", "Watch addresses, entities and protocols for changes in real time."),
    ("analyze", "Analyze", "Query chains at scale with SQL, APIs and code."),
]
STAGE_IDS = [s[0] for s in STAGES]
COST_LABEL = {"free": "Free", "freemium": "Free tier", "paid": "Paid", "open-source": "Open source"}


def esc(s) -> str:
    return html.escape("" if s is None else str(s), quote=True)


def slugify(name: str) -> str:
    s = re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")
    return s or "item"


def load(name):
    return json.loads((DATA / name).read_text())


# --------------------------------------------------------------------------- data

class Site:
    def __init__(self):
        self.tools = load("tools.json")
        self.categories = {c["id"]: c for c in load("categories.json")}
        self.sources = load("sources.json")
        self.heuristics = load("heuristics.json")
        self.playbooks = load("playbooks.json")
        self.paths = load("paths.json")
        self.glossary = load("glossary.json")
        self.methodology = load("methodology.json")
        self.utxo = load("utxo.json")
        self.tags = load("tags.json")
        self.errors: list[str] = []
        self._validate_collections()

        self.by_name = {}
        for t in self.tools:
            t.setdefault("slug", slugify(t["name"]))
            key = t["name"].lower()
            if key in self.by_name:
                self.errors.append(f"duplicate tool name: {t['name']}")
            self.by_name[key] = t
            for alias in t.get("aliases", []):
                self.by_name[alias.lower()] = t
            if t.get("category") not in self.categories:
                self.errors.append(f"{t['name']}: unknown category {t.get('category')}")
            for st in t.get("stages", []):
                if st not in STAGE_IDS:
                    self.errors.append(f"{t['name']}: unknown stage {st}")
        self.src_by_name = {}
        for s in self.sources:
            s.setdefault("slug", slugify(s["name"]))
            self.src_by_name[s["name"].lower()] = s
        for h in self.heuristics:
            h.setdefault("slug", slugify(h["name"]))
        for p in self.playbooks:
            p.setdefault("slug", slugify(p["title"]))

        # reverse cross-references
        self.tool_playbooks = defaultdict(list)
        for p in self.playbooks:
            for name in self._playbook_tool_names(p):
                t = self.tool(name, f"playbook '{p['title']}'")
                if t and p not in self.tool_playbooks[t["slug"]]:
                    self.tool_playbooks[t["slug"]].append(p)
        self.tool_heuristics = defaultdict(list)
        for h in self.heuristics:
            for name in h.get("tools", []):
                t = self.tool(name, f"heuristic '{h['name']}'")
                if t:
                    self.tool_heuristics[t["slug"]].append(h)
        self.tool_paths = defaultdict(list)
        for path in self.paths:
            for step in path["steps"]:
                for name in step.get("tools", []):
                    t = self.tool(name, f"path '{path['title']}'")
                    if t and path not in self.tool_paths[t["slug"]]:
                        self.tool_paths[t["slug"]].append(path)
                for name in step.get("sources", []):
                    self.source(name, f"path '{path['title']}'")
        # tool "related" lists become symmetric
        self.related = defaultdict(set)
        for t in self.tools:
            for name in t.get("related", []):
                r = self.by_name.get(name.lower())
                if not r:
                    self.errors.append(f"{t['name']}: unknown related tool '{name}'")
                elif r is not t:
                    self.related[t["slug"]].add(r["slug"])
                    self.related[r["slug"]].add(t["slug"])
        for t in self.tools:
            for name in t.get("sources", []):
                self.source(name, f"tool '{t['name']}'")
        for h in self.heuristics:
            for name in h.get("sources", []):
                self.source(name, f"heuristic '{h['name']}'")
        for p in self.playbooks:
            for name in p.get("sources", []):
                self.source(name, f"playbook '{p['title']}'")

    def _validate_collections(self):
        collections = [
            ("tool", self.tools, "name"), ("source", self.sources, "name"),
            ("heuristic", self.heuristics, "name"), ("playbook", self.playbooks, "title"),
            ("learning path", self.paths, "title"), ("glossary term", self.glossary, "term"),
        ]
        for kind, items, key in collections:
            seen = set()
            slugs = set()
            for item in items:
                identity = item[key].lower()
                slug = slugify(item[key])
                if identity in seen:
                    self.errors.append(f"duplicate {kind}: {item[key]}")
                if slug in slugs:
                    self.errors.append(f"duplicate {kind} slug: {slug}")
                seen.add(identity)
                slugs.add(slug)
        for t in self.tools:
            for field in ("url", "evidence_url", "best_for", "limitations", "status_note"):
                if not t.get(field):
                    self.errors.append(f"{t['name']}: missing {field}")
            for field in ("url", "evidence_url"):
                if t.get(field) and not t[field].startswith("https://"):
                    self.errors.append(f"{t['name']}: {field} must use HTTPS")
            if t.get("cost") not in COST_LABEL:
                self.errors.append(f"{t['name']}: unknown cost {t.get('cost')}")
            if not t.get("chains") or not t.get("stages") or not t.get("how_to_use"):
                self.errors.append(f"{t['name']}: chains, stages and how_to_use are required")
        for s in self.sources:
            if s.get("category") not in {c for c, _ in SRC_CATS}:
                self.errors.append(f"{s['name']}: unknown source category {s.get('category')}")
            for field in ("url", "best_for", "why_trust"):
                if not s.get(field):
                    self.errors.append(f"{s['name']}: missing {field}")
            if not s.get("url", "").startswith("https://"):
                self.errors.append(f"{s['name']}: URL must use HTTPS")
        for h in self.heuristics:
            if h.get("model") not in ("utxo", "account", "both"):
                self.errors.append(f"{h['name']}: unknown model {h.get('model')}")
            if h.get("signal_strength") not in ("strong", "moderate", "weak"):
                self.errors.append(f"{h['name']}: unknown signal strength")
            if not h.get("description") or not h.get("false_positives") or not h.get("source_urls"):
                self.errors.append(f"{h['name']}: description, false positives and sources required")
            for url in h.get("source_urls", []):
                if not url.startswith("https://"):
                    self.errors.append(f"{h['name']}: source URL must use HTTPS: {url}")
        historical = self.utxo["historical"]
        if sum(b["count"] for b in historical["bins"]) != historical["total_outputs"]:
            self.errors.append("historical UTXO bin counts do not sum to the published total")
        for b in historical["bins"]:
            if not isinstance(b["count"], int) or b["count"] < 0 or not isinstance(b["btc_rounded"], int) or b["btc_rounded"] < 0:
                self.errors.append(f"invalid historical UTXO bin: {b['label']}")
        if historical["block_height"] != 892385 or historical["date"] != "2025-04-14":
            self.errors.append("historical UTXO snapshot must remain pinned to block 892385 / 2025-04-14")
        if self.tags.get("license") != "MIT" or not self.tags.get("commit"):
            self.errors.append("tag snapshot is missing its pinned source or license")
        addresses = set()
        for tag in self.tags.get("tags", []):
            for field in ("address", "label", "source", "lastmod", "pack", "pack_url", "pack_sha256"):
                if not tag.get(field):
                    self.errors.append(f"tag snapshot: missing {field}")
            if tag.get("address") in addresses:
                self.errors.append(f"duplicate tag snapshot address: {tag.get('address')}")
            addresses.add(tag.get("address"))
            if not tag.get("source", "").startswith("https://") or not tag.get("pack_url", "").startswith("https://"):
                self.errors.append("tag snapshot sources must use HTTPS")
        if len(addresses) != 8:
            self.errors.append("tag snapshot must contain eight distinct addresses")

    @staticmethod
    def _playbook_tool_names(p):
        names = list(p.get("tools", []))
        for step in p.get("steps", []):
            names += step.get("tools", [])
        return names

    def tool(self, name, where):
        t = self.by_name.get(name.lower())
        if not t:
            self.errors.append(f"unknown tool '{name}' referenced in {where}")
        return t

    def source(self, name, where):
        s = self.src_by_name.get(name.lower())
        if not s:
            self.errors.append(f"unknown source '{name}' referenced in {where}")
        return s


# --------------------------------------------------------------------------- layout

NAV = [
    ("index.html", "Home"),
    ("start.html", "Start here"),
    ("tools/index.html", "Tools"),
    ("bitcoin.html", "Bitcoin UTXO map"),
    ("methodology.html", "Methodology"),
    ("playbooks/index.html", "Monitoring playbooks"),
    ("learn.html", "Learning paths"),
    ("library.html", "Library"),
    ("matrix.html", "Cross-reference"),
    ("glossary.html", "Glossary"),
]


def page(title, body, depth=0, active="", description="", extra_head=""):
    pre = "../" * depth
    nav = "".join(
        f'<a href="{pre}{href}"{" aria-current=\"page\"" if href == active else ""}>{esc(label)}</a>'
        for href, label in NAV
    )
    desc = description or "A cross-referenced field guide to on-chain attribution and monitoring: tools, methods, playbooks and sources."
    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>{esc(title)} · The Vigilance</title>
<meta name="description" content="{esc(desc)}">
<link rel="stylesheet" href="{pre}assets/style.css">
{extra_head}
</head>
<body>
<a class="skip" href="#main">Skip to content</a>
<header class="masthead">
  <a class="wordmark" href="{pre}index.html"><span class="mark" aria-hidden="true">◉</span> The Vigilance</a>
  <span class="strap">Field guide to on-chain attribution &amp; monitoring</span>
  <nav id="sitenav" class="sitenav" aria-label="Site">{nav}</nav>
</header>
<main id="main">
{body}
</main>
<footer class="colophon">
  <p>The Vigilance is an independent, open reference. Last reviewed {UPDATED}. Entries link to the evidence consulted; they are not a guarantee of current availability, features or pricing. Nothing here is legal, compliance or investment advice.</p>
  <p><a href="https://github.com/campion21/the-vigilance">Source &amp; data on GitHub</a> · <a href="https://github.com/campion21/the-vigilance/issues">Suggest a correction</a> · Content CC0</p>
</footer>
<script src="{pre}assets/utxo.js" defer></script>
<script src="{pre}assets/app.js" defer></script>
</body>
</html>
"""


def cost_badge(cost):
    return f'<span class="badge cost-{esc(cost)}">{esc(COST_LABEL.get(cost, cost))}</span>'


def stage_chips(stages, pre=""):
    return "".join(f'<a class="chip stage" href="{pre}tools/index.html#stage={s}">{esc(dict((a, b) for a, b, _ in STAGES)[s])}</a>' for s in stages)


def ext(url, label=None):
    return f'<a href="{esc(url)}" rel="noopener" target="_blank">{esc(label or url)}</a>'


def tool_link(site, name, pre):
    t = site.by_name.get(name.lower())
    if not t:
        return esc(name)
    return f'<a class="toollink" href="{pre}tools/{t["slug"]}.html">{esc(t["name"])}</a>'


def link_tools(site, names, pre):
    return ", ".join(tool_link(site, n, pre) for n in names)


def inline_md(text, site=None, pre=""):
    """Tiny markup: `code`, **bold**, [[Tool Name]] cross-links, [label](url)."""
    s = esc(text)
    s = re.sub(r"`([^`]+)`", r"<code>\1</code>", s)
    s = re.sub(r"\*\*([^*]+)\*\*", r"<strong>\1</strong>", s)
    s = re.sub(r"\[([^\]]+)\]\((https?://[^)\s]+)\)", r'<a href="\2" rel="noopener" target="_blank">\1</a>', s)
    if site is not None:
        def repl(m):
            name = html.unescape(m.group(1))
            t = site.by_name.get(name.lower())
            if not t:
                site.errors.append(f"unknown inline tool [[{name}]]")
                return esc(name)
            return f'<a class="toollink" href="{pre}tools/{t["slug"]}.html">{esc(t["name"])}</a>'
        s = re.sub(r"\[\[([^\]]+)\]\]", repl, s)
    return s


# --------------------------------------------------------------------------- pages

def build_tool_card(site, t, pre):
    cat = site.categories[t["category"]]
    chains = ", ".join(t.get("chains", []))
    data_attrs = (
        f'data-stages="{esc(" ".join(t.get("stages", [])))}" '
        f'data-cost="{esc(t.get("cost"))}" data-cat="{esc(t["category"])}" '
        f'data-chains="{esc("|".join(c.lower() for c in t.get("chains", [])))}" '
        f'data-text="{esc((t["name"] + " " + t.get("best_for", "") + " " + chains + " " + cat["label"]).lower())}"'
    )
    return f"""<article class="toolrow" id="{t['slug']}" {data_attrs}>
  <div class="tr-main">
    <h3><a href="{pre}tools/{t['slug']}.html">{esc(t['name'])}</a></h3>
    <p>{esc(t.get('best_for', ''))}</p>
  </div>
  <div class="tr-meta">
    {cost_badge(t.get('cost'))}
    <span class="cat">{esc(cat['label'])}</span>
    <span class="chains">{esc(chains)}</span>
  </div>
</article>"""


def build_tools_index(site):
    pre = "../"
    groups = defaultdict(list)
    for t in site.tools:
        groups[t["category"]].append(t)
    chains = sorted({c for t in site.tools for c in t.get("chains", [])}, key=lambda c: (-sum(c in t.get("chains", []) for t in site.tools), c))
    cat_order = [c for c in site.categories if groups.get(c)]
    stage_opts = "".join(f'<option value="{a}">{esc(b)}</option>' for a, b, _ in STAGES)
    cat_opts = "".join(f'<option value="{c}">{esc(site.categories[c]["label"])}</option>' for c in cat_order)
    chain_opts = "".join(f'<option value="{esc(c.lower())}">{esc(c)}</option>' for c in chains[:30])
    cost_opts = "".join(f'<option value="{k}">{esc(v)}</option>' for k, v in COST_LABEL.items())
    sections = []
    for c in cat_order:
        cat = site.categories[c]
        rows = "\n".join(build_tool_card(site, t, pre) for t in sorted(groups[c], key=lambda t: t["name"].lower()))
        sections.append(f"""<details class="toolgroup-details" id="cat-{c}" data-group="{c}">
  <summary class="toolgroup-header">
    <div class="tgh-text">
      <h2>{esc(cat['label'])}</h2>
      <p>{esc(cat['blurb'])}</p>
    </div>
    <span class="tgh-count">{len(groups[c])} tools</span>
  </summary>
  <div class="toolgroup-content">
    {rows}
  </div>
</details>""")
    body = f"""<div class="pagehead">
  <p class="eyebrow">Directory · {len(site.tools)} tools</p>
  <h1>Tools</h1>
  <p class="lede">A practical catalogue of explorers, tracing systems, datasets and monitoring infrastructure. Filter by workflow stage, chain or access model; check the provider for current features and pricing.</p>
</div>

<section class="task-landing">
  <h2>Common tasks</h2>
  <div class="task-grid">
    <a href="#stage=observe" class="task-card"><strong>Observe</strong><span>Look up an address or transaction</span></a>
    <a href="#stage=trace" class="task-card"><strong>Trace</strong><span>Follow value hop-by-hop</span></a>
    <a href="#stage=attribute" class="task-card"><strong>Attribute</strong><span>Connect addresses to entities</span></a>
    <a href="#stage=monitor" class="task-card"><strong>Monitor</strong><span>Watch addresses in real time</span></a>
  </div>
</section>

<form class="filters" role="search" onsubmit="return false">
  <label>Search <input type="search" id="q" placeholder="e.g. bridge, Solana, labels" autocomplete="off"></label>
  <label>Stage <select id="f-stage"><option value="">All stages</option>{stage_opts}</select></label>
  <label>Type <select id="f-cat"><option value="">All types</option>{cat_opts}</select></label>
  <label>Chain <select id="f-chain"><option value="">All chains</option>{chain_opts}</select></label>
  <label>Cost <select id="f-cost"><option value="">Any cost</option>{cost_opts}</select></label>
  <button class="button ghost clearfilters" type="reset">Clear filters</button>
  <output id="count" aria-live="polite">{len(site.tools)} tools</output>
</form>
<noscript><p class="notice">Filtering needs JavaScript. Every tool and category remains listed below without it.</p></noscript>
<div id="toolgroups">
{''.join(sections)}
</div>
<p class="empty" id="empty" role="status" hidden>No tools match those filters. Clear a filter or try a broader search.</p>"""
    return page("Tools", body, depth=1, active="tools/index.html",
                description=f"{len(site.tools)} on-chain attribution and monitoring tools, filterable by stage, chain and access model.")


def build_tool_page(site, t):
    pre = "../"
    cat = site.categories[t["category"]]
    steps = "".join(f"<li>{inline_md(s, site, pre)}</li>" for s in t.get("how_to_use", []))
    related = sorted(site.related.get(t["slug"], []))
    rel_html = "".join(
        f'<li><a href="{s}.html">{esc(next(x for x in site.tools if x["slug"] == s)["name"])}</a> <span class="muted">— {esc(site.categories[next(x for x in site.tools if x["slug"] == s)["category"]]["label"])}</span></li>'
        for s in related)
    pbs = "".join(f'<li><a href="{pre}playbooks/{p["slug"]}.html">{esc(p["title"])}</a></li>' for p in site.tool_playbooks.get(t["slug"], []))
    hs = "".join(f'<li><a href="{pre}methodology.html#{h["slug"]}">{esc(h["name"])}</a></li>' for h in site.tool_heuristics.get(t["slug"], []))
    lps = "".join(f'<li><a href="{pre}learn.html#{slugify(p["title"])}">{esc(p["title"])}</a></li>' for p in site.tool_paths.get(t["slug"], []))
    same_cat = [x for x in site.tools if x["category"] == t["category"] and x is not t]
    alt = ", ".join(f'<a href="{x["slug"]}.html">{esc(x["name"])}</a>' for x in sorted(same_cat, key=lambda x: x["name"].lower()))
    xref = ""
    if pbs:
        xref += f'<section><h2>Used in playbooks</h2><ul>{pbs}</ul></section>'
    if hs:
        xref += f'<section><h2>Helps apply these heuristics</h2><ul>{hs}</ul></section>'
    if lps:
        xref += f'<section><h2>Appears in learning paths</h2><ul>{lps}</ul></section>'
    if rel_html:
        xref += f'<section><h2>Pairs well with</h2><ul>{rel_html}</ul></section>'
    if alt:
        xref += f'<section><h2>Other {esc(cat["label"].lower())}</h2><p>{alt}</p></section>'
    evidence = ""
    if t.get("evidence_url"):
        evidence = f' Evidence: {ext(t["evidence_url"], re.sub(r"^https?://(www\.)?", "", t["evidence_url"])[:70])}'
    source_links = []
    for name in t.get("sources", []):
        src = site.src_by_name.get(name.lower())
        if src:
            source_links.append(f'<a href="{pre}library.html#{src["slug"]}">{esc(src["name"])}</a>')
    sources_section = ""
    if source_links:
        sources_section = f'<section><h2>Related library sources</h2><ul>{source_links}</ul></section>'
    body = f"""<nav class="crumbs"><a href="index.html">Tools</a> › <a href="index.html#cat-{t['category']}">{esc(cat['label'])}</a></nav>
<article class="tooldetail">
  <header class="pagehead">
    <p class="eyebrow">{esc(cat['label'])}</p>
    <h1>{esc(t['name'])}</h1>
    <p class="lede">{esc(t.get('best_for', ''))}</p>
    <p class="actions"><a class="button" href="{esc(t['url'])}" rel="noopener" target="_blank">Open {esc(t['name'])} ↗</a></p>
  </header>
  <dl class="facts">
    <div><dt>Access model</dt><dd>{cost_badge(t.get('cost'))}<p class="muted small">Not a price quote. Check the provider for current plans and limits.</p></dd></div>
    <div><dt>Chains</dt><dd>{esc(', '.join(t.get('chains', [])) or '—')}</dd></div>
    <div><dt>Workflow stages</dt><dd>{stage_chips(t.get('stages', []), pre)}</dd></div>
    <div><dt>Website</dt><dd>{ext(t['url'], re.sub(r'^https?://(www\.)?', '', t['url']).rstrip('/'))}</dd></div>
  </dl>
  <div class="cols">
    <div>
      <section><h2>How to start</h2><ol class="steps">{steps}</ol></section>
{('      ' + sources_section) if sources_section else ''}
      <section><h2>Limits to keep in mind</h2><p>{inline_md(t.get('limitations', ''), site, pre)}</p></section>
      <section class="verify"><h2>Verification note</h2><p>{esc(t.get('status_note', ''))}{evidence}</p></section>
    </div>
    <aside class="xref">{xref}</aside>
  </div>
</article>"""
    return page(t["name"], body, depth=1, active="tools/index.html", description=t.get("best_for", ""))


def build_home(site):
    counts = defaultdict(int)
    for t in site.tools:
        for s in t.get("stages", []):
            counts[s] += 1
    stage_cards = "".join(
        f'<li><a href="tools/index.html#stage={a}"><span class="num">{i + 1:02d}</span><strong>{esc(b)}</strong><span>{esc(d)}</span><em>{counts[a]} tools</em></a></li>'
        for i, (a, b, d) in enumerate(STAGES))
    pb = "".join(f'<li><a href="playbooks/{p["slug"]}.html"><strong>{esc(p["title"])}</strong><span>{esc(p["question"])}</span></a></li>' for p in site.playbooks)
    body = f"""<section class="hero">
  <p class="eyebrow">An open field guide</p>
  <h1>Who is behind a wallet, and what are they about to do?</h1>
  <p class="lede">On-chain attribution connects addresses to people, companies and protocols through evidence and inference. Monitoring watches those addresses and entities for changes. This guide gathers {len(site.tools)} tools, {len(site.sources)} library sources and {len(site.heuristics)} attribution heuristics, then connects them through methods, playbooks and learning paths.</p>
  <p class="actions"><a class="button" href="start.html">Start here</a> <a class="button ghost" href="tools/index.html">Browse all tools</a></p>
</section>

<section class="band utxocallout">
  <div>
    <p class="eyebrow">Bitcoin · historical + on-request data</p>
    <h2>Explore the UTXO map</h2>
    <p>See a pinned distribution of individual unspent outputs from block 892385 (2025-04-14), distinguish outputs from address balances and entity holdings, and look up eight source-identified address tags offline. A separate, deliberately requested Bitview feed summarizes creation heights—not denominations—and never supplies ownership labels.</p>
  </div>
  <p class="actions"><a class="button" href="bitcoin.html">Open the UTXO map</a> <a class="button ghost" href="bitcoin.html#attribution">Check an address tag</a></p>
</section>

<section class="band">
  <h2>The investigation loop</h2>
  <p class="sectionlede">Most work moves through six stages. Each stage links to the tools filtered for it.</p>
  <ol class="loop">{stage_cards}</ol>
</section>

<section class="band split">
  <div>
    <h2>Methodology first</h2>
    <p>Tools only show data. Attribution is a judgment. The <a href="methodology.html">methodology</a> page explains how the main heuristics work, where they break, and how to grade confidence so a link the graph proves stays separate from one you inferred.</p>
    <ul class="ticks">
      <li><a href="methodology.html#confidence">A four-level confidence scale</a></li>
      <li><a href="methodology.html#heuristics">{len(site.heuristics)} heuristics with known false positives</a></li>
      <li><a href="methodology.html#writeup">A write-up template that states what the evidence does not prove</a></li>
    </ul>
  </div>
  <div>
    <h2>Pick a path</h2>
    <ul class="pathlist">{''.join(f'<li><a href="learn.html#{slugify(p["title"])}"><strong>{esc(p["title"])}</strong><span>{esc(p["summary"])}</span></a></li>' for p in site.paths)}</ul>
  </div>
</section>

<section class="band">
  <h2>Monitoring playbooks</h2>
  <p class="sectionlede">Repeatable plans for signals that matter: what to watch, which tools and data to use, and the usual false alarms.</p>
  <ul class="pbgrid">{pb}</ul>
</section>"""
    return page("Field guide to on-chain attribution & monitoring", body, active="index.html")


def build_start(site):
    pre = ""
    q = load("start.json")
    blocks = []
    for item in q:
        tools = link_tools(site, item.get("tools", []), pre)
        for n in item.get("tools", []):
            site.tool(n, "start page")
        more = ""
        if item.get("see"):
            more = f' <a class="more" href="{esc(item["see"])}">Read more →</a>'
        blocks.append(f"""<li><h3>{esc(item['need'])}</h3><p>{inline_md(item['answer'], site, pre)}{more}</p><p class="uses"><span>Reach for</span> {tools}</p></li>""")
    body = f"""<div class="pagehead">
  <p class="eyebrow">Start here</p>
  <h1>What are you trying to do?</h1>
  <p class="lede">Find your question below, then use the tools linked to it. If you are new to the field, follow the <a href="learn.html">learning paths</a> first. They teach the concepts in order.</p>
</div>
<ol class="needs">{''.join(blocks)}</ol>"""
    return page("Start here", body, active="start.html")


def build_methodology(site):
    pre = ""
    m = load("methodology.json")
    conf = "".join(
        f'<tr><th scope="row"><span class="lvl lvl-{i}">{esc(c["level"])}</span></th><td>{inline_md(c["meaning"])}</td><td>{inline_md(c["example"])}</td><td>{inline_md(c["language"])}</td></tr>'
        for i, c in enumerate(m["confidence"]))
    def hblock(h):
        fps = "".join(f"<li>{inline_md(f, site, pre)}</li>" for f in h.get("false_positives", []))
        srcs = " · ".join(ext(u, re.sub(r"^https?://(www\.)?", "", u)[:48]) for u in h.get("source_urls", []))
        library = []
        for name in h.get("sources", []):
            src = site.src_by_name.get(name.lower())
            if src:
                library.append(f'<a href="library.html#{src["slug"]}">{esc(src["name"])}</a>')
        tools = link_tools(site, h.get("tools", []), pre)
        return f"""<article class="heuristic" id="{h['slug']}">
  <header><h3>{esc(h['name'])}</h3><span class="badge model">{esc({'utxo': 'UTXO', 'account': 'Account / EVM', 'both': 'Any chain'}.get(h.get('model'), h.get('model', '')))}</span> <span class="badge strength-{esc(h.get('signal_strength', ''))}">{esc((h.get('signal_strength') or '').title())} signal</span></header>
  <p>{inline_md(h['description'], site, pre)}</p>
  {'<h4>False positives</h4><ul>' + fps + '</ul>' if fps else ''}
  {'<p class="uses"><span>Apply with</span> ' + tools + '</p>' if tools else ''}
  {'<p class="srcs"><span>Library</span> ' + ' · '.join(library) + '</p>' if library else ''}
  {'<p class="srcs"><span>Primary links</span> ' + srcs + '</p>' if srcs else ''}
</article>"""
    utxo = "".join(hblock(h) for h in site.heuristics if h.get("model") == "utxo")
    acct = "".join(hblock(h) for h in site.heuristics if h.get("model") == "account")
    both = "".join(hblock(h) for h in site.heuristics if h.get("model") not in ("utxo", "account"))
    principles = "".join(f"<li><strong>{esc(p['title'])}.</strong> {inline_md(p['body'], site, pre)}</li>" for p in m["principles"])
    workflow = "".join(f"<li><strong>{esc(s['title'])}</strong><p>{inline_md(s['body'], site, pre)}</p></li>" for s in m["workflow"])
    template = "\n".join(m["writeup_template"])
    toc = """<nav class="toc" aria-label="On this page"><strong>On this page</strong>
<a href="#principles">Principles</a><a href="#workflow">Investigation workflow</a><a href="#confidence">Confidence scale</a><a href="#heuristics">Heuristics</a><a href="#utxo">· UTXO</a><a href="#account">· Account / EVM</a><a href="#both">· Any chain</a><a href="#writeup">Write-up template</a></nav>"""
    body = f"""<div class="pagehead">
  <p class="eyebrow">Methodology</p>
  <h1>How attribution actually works</h1>
  <p class="lede">{inline_md(m['intro'], site, pre)}</p>
</div>
<div class="withtoc">
{toc}
<div class="prose">
<section id="principles"><h2>Principles</h2><ol class="principles">{principles}</ol></section>
<section id="workflow"><h2>Investigation workflow</h2><ol class="workflow">{workflow}</ol></section>
<section id="confidence"><h2>Confidence scale</h2><p>{inline_md(m['confidence_intro'])}</p>
<div class="tablewrap"><table class="conf"><thead><tr><th>Level</th><th>What it means</th><th>Typical evidence</th><th>How to phrase it</th></tr></thead><tbody>{conf}</tbody></table></div></section>
<section id="heuristics"><h2>Heuristics</h2><p>{inline_md(m['heuristics_intro'])}</p>
<h3 class="subhead" id="utxo">Bitcoin and other UTXO chains</h3>{utxo}
<h3 class="subhead" id="account">Account-based chains (Ethereum, L2s, Solana, Tron)</h3>{acct}
<h3 class="subhead" id="both">Any chain</h3>{both}
</section>
<section id="writeup"><h2>Write-up template</h2><p>{inline_md(m['writeup_intro'])}</p><pre class="template">{esc(template)}</pre></section>
</div></div>"""
    return page("Methodology", body, active="methodology.html",
                description="How on-chain attribution heuristics work, where they fail, and how to grade confidence.")


def build_playbooks_index(site):
    pre = "../"
    items = "".join(
        f'<li><a href="{p["slug"]}.html"><strong>{esc(p["title"])}</strong><span>{esc(p["question"])}</span><em>{len(set(site._playbook_tool_names(p)))} tools</em></a></li>'
        for p in site.playbooks)
    body = f"""<div class="pagehead"><p class="eyebrow">Monitoring</p><h1>Monitoring playbooks</h1>
<p class="lede">Each playbook covers one kind of on-chain event. It lists what to watch, how to set up the watch, which data and tools to use, how to tell signal from noise, and what to report.</p></div>
<ul class="pbgrid">{items}</ul>"""
    return page("Monitoring playbooks", body, depth=1, active="playbooks/index.html")


def build_playbook(site, p):
    pre = "../"
    steps = "".join(
        f'<li><strong>{esc(s["title"])}</strong><p>{inline_md(s["body"], site, pre)}</p>{"<p class=uses><span>Tools</span> " + link_tools(site, s.get("tools", []), pre) + "</p>" if s.get("tools") else ""}</li>'
        for s in p["steps"])
    signals = "".join(f"<li>{inline_md(x, site, pre)}</li>" for x in p.get("signals", []))
    noise = "".join(f"<li>{inline_md(x, site, pre)}</li>" for x in p.get("false_positives", []))
    data = "".join(f"<li>{inline_md(x, site, pre)}</li>" for x in p.get("data", []))
    report = "".join(f"<li>{inline_md(x, site, pre)}</li>" for x in p.get("report", []))
    tools = sorted({site.by_name[n.lower()]["slug"]: site.by_name[n.lower()] for n in site._playbook_tool_names(p) if n.lower() in site.by_name}.values(), key=lambda t: t["name"].lower())
    toolbox = "".join(f'<li><a href="{pre}tools/{t["slug"]}.html">{esc(t["name"])}</a> {cost_badge(t.get("cost"))}</li>' for t in tools)
    others = "".join(f'<li><a href="{o["slug"]}.html">{esc(o["title"])}</a></li>' for o in site.playbooks if o is not p)
    body = f"""<nav class="crumbs"><a href="index.html">Monitoring playbooks</a></nav>
<div class="pagehead"><p class="eyebrow">Playbook</p><h1>{esc(p['title'])}</h1><p class="lede">{inline_md(p['why'], site, pre)}</p></div>
<div class="cols">
<div class="prose">
<section><h2>Signals worth an alert</h2><ul>{signals}</ul></section>
<section><h2>Set it up</h2><ol class="workflow">{steps}</ol></section>
<section><h2>Data to use</h2><ul>{data}</ul></section>
<section><h2>Common false alarms</h2><ul class="warn">{noise}</ul></section>
<section><h2>What a good alert says</h2><ul>{report}</ul></section>
</div>
<aside class="xref"><section><h2>Toolbox</h2><ul class="toolbox">{toolbox}</ul></section><section><h2>Other playbooks</h2><ul>{others}</ul></section></aside>
</div>"""
    return page(p["title"], body, depth=1, active="playbooks/index.html", description=p["question"])


def build_learn(site):
    pre = ""
    blocks = []
    for path in site.paths:
        steps = []
        for i, s in enumerate(path["steps"], 1):
            srcs = []
            for n in s.get("sources", []):
                src = site.src_by_name.get(n.lower())
                if src:
                    srcs.append(f'<a href="library.html#{src["slug"]}">{esc(src["name"])}</a>')
            tools = link_tools(site, s.get("tools", []), pre)
            steps.append(f"""<li><span class="num">{i:02d}</span><div><strong>{esc(s['title'])}</strong><p>{inline_md(s['body'], site, pre)}</p>
{'<p class="uses"><span>Read</span> ' + ', '.join(srcs) + '</p>' if srcs else ''}
{'<p class="uses"><span>Practice with</span> ' + tools + '</p>' if tools else ''}
{'<p class="exercise"><span>Exercise</span> ' + inline_md(s['exercise'], site, pre) + '</p>' if s.get('exercise') else ''}</div></li>""")
        blocks.append(f"""<section class="path" id="{slugify(path['title'])}"><header><p class="eyebrow">{esc(path['level'])} · {esc(path['time'])}</p><h2>{esc(path['title'])}</h2><p>{esc(path['summary'])}</p></header><ol class="pathsteps">{''.join(steps)}</ol></section>""")
    body = f"""<div class="pagehead"><p class="eyebrow">Learn</p><h1>Learning paths</h1>
<p class="lede">Ordered study plans that pair reading with hands-on exercises on real, public data. Each step links to the tools and sources it uses.</p></div>
<nav class="jump">{''.join(f'<a href="#{slugify(p["title"])}">{esc(p["title"])}</a>' for p in site.paths)}</nav>
{''.join(blocks)}"""
    return page("Learning paths", body, active="learn.html")


SRC_CATS = [
    ("guide-book", "Guides & books"), ("course", "Courses & certifications"), ("paper", "Research papers"),
    ("case-study", "Case studies & primary documents"), ("report", "Annual reports"), ("incident-db", "Incident databases"),
    ("researcher-feed", "Investigators & publications"), ("public-dataset", "Public datasets"), ("reference", "Reference"),
]


def build_library(site):
    groups = defaultdict(list)
    for s in site.sources:
        groups[s.get("category", "reference")].append(s)
    secs = []
    for cid, label in SRC_CATS:
        items = groups.get(cid)
        if not items:
            continue
        lis = "".join(
            f"""<li id="{s['slug']}"><h3>{ext(s['url'], s['name'])}{' <span class="year">' + esc(s['year']) + '</span>' if s.get('year') else ''}</h3>
<p>{esc(s.get('best_for', ''))}</p>{'<p class="muted"><span class="label">Why trust it</span> ' + esc(s['why_trust']) + '</p>' if s.get('why_trust') else ''}</li>"""
            for s in sorted(items, key=lambda s: (str(s.get("year", "")), s["name"])) )
        secs.append(f"""<details class="srcgroup-details" id="src-{cid}">
  <summary class="srcgroup-header"><h2>{esc(label)}</h2><span class="tgh-count">{len(items)} sources</span></summary>
  <ul class="sources">{lis}</ul>
</details>""")
    body = f"""<div class="pagehead"><p class="eyebrow">Library · {len(site.sources)} sources</p><h1>Library</h1>
<p class="lede">Primary documents where available: technical specifications, official data, public disclosures and incident records. Secondary research and reporting are identified as such.</p></div>

<section class="task-landing">
  <h2>Quick access</h2>
  <div class="task-grid">
    <a href="#src-incident-db" class="task-card"><strong>Incident DBs</strong><span>Hacks, exploits and losses</span></a>
    <a href="#src-researcher-feed" class="task-card"><strong>Investigators</strong><span>Feeds and publications</span></a>
    <a href="#src-public-dataset" class="task-card"><strong>Datasets</strong><span>Open-source label packs</span></a>
    <a href="#src-reference" class="task-card"><strong>Reference</strong><span>Standards and methodologies</span></a>
  </div>
</section>

<form class="filters library-filters" role="search" onsubmit="return false">
  <label>Search library <input type="search" id="sq" placeholder="e.g. ENS, bridge, report" autocomplete="off"></label>
  <output id="scount" aria-live="polite">{len(site.sources)} sources</output>
</form>

<div id="srcgroups">
{''.join(secs)}
</div>
<p class="empty" id="sempty" role="status" hidden>No sources match that search. Clear the search or try another term.</p>"""
    return page("Library", body, active="library.html")


def build_matrix(site):
    pre = ""
    head = "".join(f'<th scope="col"><abbr title="{esc(d)}">{esc(b)}</abbr></th>' for a, b, d in STAGES)
    rows = []
    for cid, cat in site.categories.items():
        ts = sorted([t for t in site.tools if t["category"] == cid], key=lambda t: t["name"].lower())
        if not ts:
            continue
        rows.append(f'<tr class="grp"><th colspan="{len(STAGES) + 3}" scope="colgroup">{esc(cat["label"])}</th></tr>')
        for t in ts:
            cells = "".join(f'<td class="{"y" if s in t.get("stages", []) else ""}">{"●" if s in t.get("stages", []) else ""}</td>' for s in STAGE_IDS)
            npb = len(site.tool_playbooks.get(t["slug"], []))
            rows.append(f'<tr><th scope="row"><a href="tools/{t["slug"]}.html">{esc(t["name"])}</a></th><td>{cost_badge(t.get("cost"))}</td>{cells}<td class="n">{npb or ""}</td></tr>')
    # chain coverage
    major = ["Bitcoin", "Ethereum", "L2s", "Solana", "Tron", "Cross-chain"]
    def has(t, c):
        cs = [x.lower() for x in t.get("chains", [])]
        if c == "L2s":
            return any(x in cs for x in ["arbitrum", "optimism", "base", "l2s", "polygon", "zksync", "evm", "multi-chain", "multichain"])
        if c == "Cross-chain":
            return t["category"] == "bridge-crosschain" or "cross-chain" in cs or "multi-chain" in cs or "multichain" in cs
        if c == "Ethereum":
            return "ethereum" in cs or "evm" in cs
        return c.lower() in cs
    chain_rows = "".join(
        f'<tr><th scope="row">{esc(c)}</th><td>{" ".join(f"<a href=tools/{t["slug"]}.html>{esc(t["name"])}</a>" for t in sorted(site.tools, key=lambda t: t["name"].lower()) if has(t, c))}</td></tr>'
        for c in major)
    body = f"""<div class="pagehead"><p class="eyebrow">Cross-reference</p><h1>Tool × workflow matrix</h1>
<p class="lede">Each tool mapped to the investigation stages it supports and the number of monitoring playbooks that use it. Use it to fill gaps in your toolkit or to find a free alternative for a stage.</p></div>
<div class="tablewrap"><table class="matrix"><thead><tr><th scope="col">Tool</th><th scope="col">Cost</th>{head}<th scope="col">Playbooks</th></tr></thead><tbody>{''.join(rows)}</tbody></table></div>
<h2 class="mt">Coverage by chain</h2>
<div class="tablewrap"><table class="chaincov"><tbody>{chain_rows}</tbody></table></div>"""
    return page("Cross-reference", body, active="matrix.html")


def build_glossary(site):
    pre = ""
    terms = sorted(site.glossary, key=lambda g: g["term"].lower())
    letters = sorted({g["term"][0].upper() for g in terms})
    items = "".join(f'<div id="{slugify(g["term"])}"><dt>{esc(g["term"])}</dt><dd>{inline_md(g["definition"], site, pre)}</dd></div>' for g in terms)
    body = f"""<div class="pagehead"><p class="eyebrow">Reference</p><h1>Glossary</h1><p class="lede">Short definitions for the terms used across this guide.</p></div>
<label class="gsearch">Filter terms <input type="search" id="gq" autocomplete="off"></label>
<noscript><p class="notice">Without JavaScript, every glossary term remains visible below.</p></noscript>
<dl class="glossary" id="glossary">{items}</dl>"""
    return page("Glossary", body, active="glossary.html")


def json_script(identifier, value):
    text = json.dumps(value, separators=(",", ":"), ensure_ascii=False)
    text = text.replace("<", "\\u003c").replace(">", "\\u003e").replace("&", "\\u0026")
    return f'<script type="application/json" id="{identifier}">{text}</script>'


def build_bitcoin(site):
    u = site.utxo
    hist, live, tip = u["historical"], u["live"], u["chain_tip"]
    total = hist["total_outputs"]
    rows = []
    for b in hist["bins"]:
        pct = 100 * b["count"] / total
        rows.append(
            f'<tr><th scope="row">{esc(b["label"])}</th><td class="num">{b["count"]:,}</td>'
            f'<td class="num">{pct:.2f}%</td><td class="bar"><span style="width:{min(pct, 100):.2f}%"></span></td>'
            f'<td class="num">{b["btc_rounded"]:,}</td></tr>')
    distinctions = "".join(
        f'<tr><th scope="row">{esc(d["term"])}</th><td>{esc(d["meaning"])}</td></tr>'
        for d in u["distinctions"])
    tag_rows = "".join(
        f'<tr><th scope="row"><code>{esc(t["address"])}</code></th><td>{esc(t["label"])}</td>'
        f'<td>{esc(t["category"] or "—")}{" · conflict" if t.get("conflict") else ""}</td>'
        f'<td>{esc(t["lastmod"])}</td><td>{ext(t["source"], "primary source")}</td>'
        f'<td>{ext(t["pack_url"], "pinned TagPack")}</td></tr>'
        for t in site.tags["tags"])
    config = {
        "live": live, "tip": tip, "tags_commit": site.tags["commit"],
        "tags_checked": site.tags["source_checked"],
    }
    toc_block = """<nav class="toc" aria-label="On this page"><strong>On this page</strong>
<a href="#historical">Historical size table</a><a href="#distinctions">What is being counted</a><a href="#attribution">Address tag lookup</a><a href="#live">On-request feed</a><a href="#gap">What is missing</a><a href="#sources">Sources</a></nav>"""
    body = f"""<div class="pagehead">
  <p class="eyebrow">Bitcoin · partial map</p>
  <h1>UTXO distribution and address tags</h1>
  <p class="lede">This page separates a <strong>historical aggregate</strong>, an <strong>on-request third-party summary</strong>, and a <strong>small offline tag snapshot</strong>. They come from different sources, blocks and methods. None is a current complete ownership map of every unspent output.</p>
  <p class="actions"><a class="button ghost" href="index.html">← Home</a> <a class="button ghost" href="start.html">Start with Bitcoin basics</a></p>
</div>
<div class="alert alert-historical"><strong>Historical data is not current.</strong> The size table below is a pinned report for block {hist['block_height']} ({hist['date']}). It contains aggregate counts and rounded values, not live UTXO rows, outpoints, addresses, ownership claims or labels. Do not present it as today's UTXO set.</div>

<div class="withtoc">
{toc_block}
<div class="prose">
<section id="historical" class="scrolltarget">
  <h2>Historical size distribution</h2>
  <p>{esc(hist['method_note'])}</p>
  <p class="factline">Snapshot: <strong>block {hist['block_height']}</strong> · <strong>{hist['date']}</strong> · {total:,} unspent outputs reported in total. Counts and rounded values describe the same pinned snapshot; both are historical.</p>
  <div class="tablewrap"><table class="utxobins">
    <thead><tr><th scope="col">Published size range</th><th scope="col">Outputs</th><th scope="col">Share of count</th><th scope="col">Relative count</th><th scope="col">Value (BTC, rounded)</th></tr></thead>
    <tbody>{''.join(rows)}</tbody>
  </table></div>
  <p class="muted small">The share column is computed here from the published counts and the report's stated total; the BTC column is the report's own whole-BTC rounding. Do not sum the rounded values as if they were exact. Bin boundaries are copied as published, not redefined here.</p>
  <p>Primary source: {ext(hist['source_url'], hist['source_name'])} · <a href="library.html#mempool-research-utxo-set-report">library note</a>.</p>
</section>

<section id="distinctions" class="scrolltarget">
  <h2>What is actually being counted</h2>
  <div class="tablewrap"><table class="distinctions"><tbody>{distinctions}</tbody></table></div>
  <p class="factline">The historical count/value table is one aggregate snapshot. The on-request Bitview count/supply describe a different, later block. The optional chain-tip check is a separate observation and may be at a different height; it does not update any size table.</p>
</section>

<section id="attribution" class="scrolltarget">
  <h2>Address-associated tags — a local, partial lookup</h2>
  <p>This is a local exact-match lookup against <strong>{len(site.tags['tags'])} historical tags</strong> selected from three pinned {ext(site.tags['repository'], 'GraphSense Public TagPacks')} files (commit <code>{esc(site.tags['commit'][:12])}</code>). The source links and TagPack <code>lastmod</code> dates are shown with each result. No query is sent to this site or to a third party; the address stays in your browser.</p>
  <p><strong>A tag is an address-associated claim with provenance, not proof of UTXO ownership or a person's identity.</strong> A no-result means the address is absent from this eight-address snapshot. It does <em>not</em> mean unowned, unsanctioned, inactive or unspent. No label has been joined to the historical size table or to the on-request creation-height feed.</p>
  <form id="tag-form" class="lookupform" hidden>
    <label for="tag-address">Exact mainnet Bitcoin address</label>
    <div class="lookuprow"><input id="tag-address" name="address" type="text" maxlength="90" autocomplete="off" spellcheck="false" placeholder="e.g. 1Kr6QSydW9bFQG1mXiPNNu6WpJGmUa9i1g" aria-describedby="tag-help"><button class="button" type="submit">Check snapshot</button></div>
    <p id="tag-help" class="muted small">Base58Check P2PKH/P2SH and bech32/bech32m mainnet addresses are checked locally. Uppercase bech32 addresses are lowercased; Base58 case is significant.</p>
  </form>
  <noscript><p class="notice">JavaScript is off: use the complete snapshot table below. The lookup cannot run without it.</p></noscript>
  <output id="tag-result" class="lookupresult" role="status" aria-live="polite">{len(site.tags['tags'])} source-identified addresses are listed below.</output>
  <details class="snaplist"><summary>View all tag-snapshot rows and their sources</summary>
  <div class="tablewrap"><table class="tagtable"><thead><tr><th scope="col">Address</th><th scope="col">TagPack label</th><th scope="col">Category</th><th scope="col">TagPack lastmod</th><th scope="col">Claim source</th><th scope="col">Pinned file</th></tr></thead><tbody>{tag_rows}</tbody></table></div>
  </details>
  <p class="muted small">Snapshot reviewed {esc(site.tags['source_checked'])}. Selected addresses were checked in the cited primary disclosures. Other tags in those TagPacks and all other label datasets are intentionally excluded. The snapshot includes no OFAC status field; check {ext('https://sanctionssearch.ofac.treas.gov/', 'OFAC’s current official service')} separately. If disagreeing claims are added, the generator marks the address as a conflict rather than choosing one.</p>
  {json_script('utxo-tags', {'tags': site.tags['tags'], 'limitations': site.tags['limitations']})}
</section>

<section id="live" class="scrolltarget">
  <h2>On-request UTXO summary from Bitview</h2>
  <div class="alert alert-request"><strong>Deliberate request only.</strong> {ext(live['endpoint'], live['endpoint'])} returns about {live['approximate_bytes_checked'] / 1000000:.1f} MB (measured {live['approximate_bytes_checked']:,} bytes during development). Nothing is fetched until you press the button. It is a third party: your IP address and interest in this endpoint are visible to it and its network provider. No polling, no background refresh.</div>
  <p>{esc(live['meaning'])} The schema's <code>height</code>, <code>hash</code>, <code>date</code>, <code>count</code> and <code>supply</code> are shown as reported. {esc(live['exclusions'])}</p>
  <p><strong>This is not live value-band data.</strong> It is not a histogram by output denomination, not a list of outpoints, and not labelled ownership. The largest creation-height rows below are grouped by the block that created the outputs: creation height, not denomination. They are not size buckets.</p>
  <div class="liveactions">
    <button id="utxo-load" class="button" type="button" hidden>Request UTXO summary (~{live['approximate_bytes_checked'] / 1000000:.0f} MB)</button>
    <button id="tip-load" class="button ghost" type="button" hidden>Check chain tip separately (tiny request)</button>
  </div>
  <noscript><p class="notice">JavaScript is off. Direct links: {ext(live['endpoint'], 'Bitview UTXO set API')} · {ext(live['schema_url'], 'OpenAPI schema')} · {ext(tip['endpoint'], 'mempool.space chain tip')}.</p></noscript>
  <p id="utxo-status" class="status" role="status" aria-live="polite">No request has been made.</p>
  <div id="utxo-result" hidden>
    <dl class="facts livefacts" id="utxo-facts"></dl>
    <h3>Largest reported creation-height rows</h3>
    <p class="muted small">Derived from <code>origins</code>. Each row is the height of the block that created outputs still unspent at the reported snapshot; count and BTC are from the same source block. This is not a denomination table.</p>
    <div class="tablewrap"><table id="origins-table"><thead><tr><th scope="col">Creation height</th><th scope="col">Unspent outputs</th><th scope="col">BTC still unspent</th></tr></thead><tbody></tbody></table></div>
  </div>
  <p id="utxo-error" class="errorbox" role="alert" hidden></p>
  <div id="tip-result" hidden><p class="status" id="tip-text"></p></div>
  <p id="tip-error" class="errorbox" role="alert" hidden></p>
  <p class="muted small">A summary is cached in your browser for {live['cache_seconds']} seconds, but only the small aggregate fields are stored—not the 12 MB origins arrays. Refresh always makes a new request. Responses that fail validation are discarded; no numbers are fabricated. Cache failures are non-fatal.</p>
  <p>Data: {ext('https://bitview.space/', 'Bitview (bitview.space)')}, {ext(live['license_url'], live['license'])}. The derived facts and creation-height table here are changes to the original data. Links: {ext(live['schema_url'], 'API schema')} · {ext(live['terms_url'], 'API terms')} · {ext(live['privacy_url'], 'privacy policy')}. Chain-tip service: {ext(tip['api_docs'], 'mempool.space API')} · {ext(tip['terms_url'], 'terms')} · {ext(tip['privacy_url'], 'privacy policy')}.</p>
  {json_script('utxo-config', config)}
</section>

<section id="gap" class="scrolltarget">
  <h2>What this map does not provide</h2>
  <p>{esc(u['full_map_gap'])}</p>
  <p>A historical complete aggregate does not contain live UTXO rows or labels, and the on-request feed does not contain ownership. For Bitcoin investigation practice, see the <a href="playbooks/bitcoin-wallet-and-utxo-investigation.html">Bitcoin UTXO playbook</a> and the methodology sections on <a href="methodology.html#confidence">confidence</a> and <a href="methodology.html#utxo">UTXO heuristics</a>. Key terms: <a href="glossary.html#utxo">UTXO</a>, <a href="glossary.html#outpoint">outpoint</a>, <a href="glossary.html#label-provenance">label provenance</a>.</p>
</section>

<section id="sources" class="scrolltarget">
  <h2>Sources and provenance</h2>
  <ul>
    <li>{ext(hist['source_url'], hist['source_name'])} — pinned historical size table.</li>
    <li>{ext(live['schema_url'], 'Bitview OpenAPI schema ' + live['schema_version_checked'])} — feed semantics, units and exclusions.</li>
    <li>{ext(site.tags['license_url'], 'GraphSense Public TagPacks MIT license')} — terms for the pinned TagPack files.</li>
    <li><a href="library.html">Library</a> — methodology references, official data formats and privacy policies.</li>
  </ul>
</section>
</div></div>"""
    return page("Bitcoin UTXO map", body, active="bitcoin.html",
                description="A clearly labeled partial Bitcoin UTXO map: pinned historical size distribution, source-identified address tags, and a deliberately requested creation-height API summary.")


def redirect(target):
    return f"""<!DOCTYPE html><html lang="en"><head><meta charset="utf-8"><title>Moved</title>
<meta http-equiv="refresh" content="0; url={target}"><link rel="canonical" href="{target}"></head>
<body><p>This page moved to <a href="{target}">{target}</a>.</p></body></html>
"""


# --------------------------------------------------------------------------- main

def write(rel, content):
    p = ROOT / rel
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(content)
    return rel


class _LinkParser(HTMLParser):
    def __init__(self):
        super().__init__()
        self.links = []
        self.ids = set()

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if attrs.get("id"):
            self.ids.add(attrs["id"])
        for name in ("href", "src"):
            if attrs.get(name):
                self.links.append(attrs[name])


def check_links(files, root=ROOT):
    bad = []
    parsed = {}
    for rel in files:
        p = root / rel
        parser = _LinkParser()
        parser.feed(p.read_text())
        parser.close()
        parsed[rel] = (p, parser)
    for rel, (p, parser) in parsed.items():
        for href in parser.links:
            if href.startswith(("http://", "https://", "mailto:", "#", "data:")):
                continue
            if href.startswith("/"):
                bad.append(f"{rel}: non-relative link {href}")
                continue
            target, _, frag = href.partition("#")
            dest = (p.parent / target).resolve() if target else p.resolve()
            if not dest.exists():
                bad.append(f"{rel}: missing {href}")
                continue
            if frag and not frag.startswith("stage=") and dest.suffix == ".html":
                rel_dest = str(dest.relative_to(root.resolve()))
                if rel_dest not in parsed:
                    bad.append(f"{rel}: cannot verify anchor {href}")
                elif frag not in parsed[rel_dest][1].ids:
                    bad.append(f"{rel}: missing anchor {href}")
    return bad


def render_site(site):
    pages = {
        "index.html": build_home(site),
        "start.html": build_start(site),
        "tools/index.html": build_tools_index(site),
        "bitcoin.html": build_bitcoin(site),
        "methodology.html": build_methodology(site),
        "playbooks/index.html": build_playbooks_index(site),
        "learn.html": build_learn(site),
        "library.html": build_library(site),
        "matrix.html": build_matrix(site),
        "glossary.html": build_glossary(site),
    }
    for t in site.tools:
        pages[f"tools/{t['slug']}.html"] = build_tool_page(site, t)
    for p in site.playbooks:
        pages[f"playbooks/{p['slug']}.html"] = build_playbook(site, p)
    pages["projects/onchain-tracing/index.html"] = redirect("../../tools/index.html")
    return pages


def main():
    site = Site()
    pages = render_site(site)
    files = [write(rel, content) for rel, content in pages.items()]

    # Remove only stale generated pages in directories owned by this generator.
    keep = set(files)
    for d in ("tools", "playbooks"):
        for f in (ROOT / d).glob("*.html"):
            rel = f"{d}/{f.name}"
            if rel not in keep:
                f.unlink()

    errors = list(site.errors)
    if "--check" in sys.argv:
        errors += check_links(files)
    print(f"built {len(files)} pages: {len(site.tools)} tools, {len(site.playbooks)} playbooks, "
          f"{len(site.sources)} sources, {len(site.heuristics)} heuristics, {len(site.glossary)} glossary terms")
    if errors:
        print("\n".join("ERROR " + e for e in errors))
        sys.exit(1)


if __name__ == "__main__":
    main()

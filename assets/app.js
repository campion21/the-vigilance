/* The Vigilance — progressive enhancement only; navigation and content work without JS. */
(function () {
  "use strict";
  var U = window.VigilanceUtxo;

  function byId(id) { return document.getElementById(id); }
  function setText(node, text) { if (node) node.textContent = String(text); }
  function show(node) { if (node) node.hidden = false; }
  function hide(node) { if (node) node.hidden = true; }

  // Tools directory filters, mirrored into the URL hash.
  var q = byId("q");
  if (q) {
    var sel = {
      stage: byId("f-stage"), cat: byId("f-cat"), chain: byId("f-chain"), cost: byId("f-cost")
    };
    var rows = Array.prototype.slice.call(document.querySelectorAll(".toolrow"));
    var groups = Array.prototype.slice.call(document.querySelectorAll(".toolgroup-details"));
    var count = byId("count");
    var empty = byId("empty");
    var form = document.querySelector(".filters");

    function readHash() {
      var h = location.hash.replace(/^#/, "");
      q.value = "";
      Object.keys(sel).forEach(function (k) { if (sel[k]) sel[k].value = ""; });
      if (!h || h.indexOf("=") === -1) return;
      h.split("&").forEach(function (kv) {
        var pair = kv.split("=");
        var value;
        try { value = decodeURIComponent(pair[1] || ""); }
        catch (error) { return; }
        if (pair[0] === "q") q.value = value;
        else if (sel[pair[0]]) sel[pair[0]].value = value;
      });
    }
    function writeHash() {
      var parts = [];
      if (q.value) parts.push("q=" + encodeURIComponent(q.value));
      Object.keys(sel).forEach(function (k) {
        if (sel[k] && sel[k].value) parts.push(k + "=" + encodeURIComponent(sel[k].value));
      });
      var url = location.pathname + location.search + (parts.length ? "#" + parts.join("&") : "");
      history.replaceState(null, "", url);
    }
    function apply() {
      var terms = q.value.toLowerCase().trim().split(/\s+/).filter(Boolean);
      var n = 0;
      rows.forEach(function (r) {
        var text = r.dataset.text || "";
        var stages = " " + (r.dataset.stages || "") + " ";
        var chains = "|" + (r.dataset.chains || "") + "|";
        var ok = terms.every(function (t) { return text.indexOf(t) !== -1; }) &&
          (!sel.stage.value || stages.indexOf(" " + sel.stage.value + " ") !== -1) &&
          (!sel.cat.value || r.dataset.cat === sel.cat.value) &&
          (!sel.cost.value || r.dataset.cost === sel.cost.value) &&
          (!sel.chain.value || chains.indexOf("|" + sel.chain.value + "|") !== -1);
        r.hidden = !ok;
        if (ok) n++;
      });
      groups.forEach(function (g) {
        var visible = g.querySelector(".toolrow:not([hidden])");
        g.hidden = !visible;
        if (visible && (terms.length > 0 || sel.stage.value || sel.cat.value || sel.chain.value || sel.cost.value)) {
          g.open = true;
        }
      });
      setText(count, n + (n === 1 ? " tool" : " tools"));
      empty.hidden = n !== 0;
    }
    readHash();
    apply();
    q.addEventListener("input", function () { apply(); writeHash(); });
    Object.keys(sel).forEach(function (k) {
      if (sel[k]) sel[k].addEventListener("change", function () { apply(); writeHash(); });
    });
    if (form) form.addEventListener("reset", function () {
      window.setTimeout(function () { apply(); writeHash(); }, 0);
    });
    window.addEventListener("hashchange", function () { readHash(); apply(); });
  }

  var gq = byId("gq");
  if (gq) {
    var items = Array.prototype.slice.call(document.querySelectorAll("#glossary > div"));
    gq.addEventListener("input", function () {
      var t = gq.value.toLowerCase();
      items.forEach(function (d) { d.hidden = Boolean(t) && d.textContent.toLowerCase().indexOf(t) === -1; });
    });
  }

  function checkDeep() {
    var h = location.hash.replace(/^#/, "");
    if (!h) return;
    var target = byId(h);
    if (target && target.tagName === "DETAILS") target.open = true;
    else if (target) {
      var g = target.closest("details");
      if (g) g.open = true;
    }
  }
  window.addEventListener("hashchange", checkDeep);
  checkDeep();

  var sq = byId("sq");
  if (sq) {
    var slis = Array.prototype.slice.call(document.querySelectorAll(".sources li"));
    var sgroups = Array.prototype.slice.call(document.querySelectorAll(".srcgroup-details"));
    var scount = byId("scount");
    var sempty = byId("sempty");
    function sapply() {
      var t = sq.value.toLowerCase().trim();
      var n = 0;
      slis.forEach(function (li) {
        var ok = !t || li.textContent.toLowerCase().indexOf(t) !== -1;
        li.hidden = !ok;
        if (ok) n++;
      });
      sgroups.forEach(function (g) {
        var visible = g.querySelector(".sources li:not([hidden])");
        g.hidden = !visible;
        if (visible && t) g.open = true;
      });
      if (scount) setText(scount, n + (n === 1 ? " source" : " sources"));
      if (sempty) sempty.hidden = n !== 0;
    }
    sq.addEventListener("input", sapply);
  }

  function readConfig(id) {
    var node = byId(id);
    if (!node) return null;
    try { return JSON.parse(node.textContent); }
    catch (error) { return null; }
  }
  function appendText(parent, tag, text, className) {
    var el = document.createElement(tag);
    el.textContent = String(text);
    if (className) el.className = className;
    parent.appendChild(el);
    return el;
  }
  function appendLink(parent, href, text) {
    var safe = U && U.safeUrl(href);
    if (!safe) { appendText(parent, "span", text); return null; }
    var a = document.createElement("a");
    a.href = safe;
    a.textContent = String(text);
    a.rel = "noopener";
    a.target = "_blank";
    parent.appendChild(a);
    return a;
  }
  function utcNow() { return new Date().toISOString().replace("T", " ").slice(0, 16) + " UTC"; }

  var config = readConfig("utxo-config");
  var tagData = readConfig("utxo-tags");
  if (!config || !config.live || !config.tip) {
    setText(byId("utxo-status"), "Page data could not be read; the historical sections remain available.");
    return;
  }
  var live = config.live;
  var tip = config.tip;
  var storage;
  try { storage = window.localStorage; } catch (error) { storage = null; }
  var LIVE_KEY = "vigilance.utxo.summary.v1";
  var TIP_KEY = "vigilance.tip.v1";
  var liveButton = byId("utxo-load");
  var tipButton = byId("tip-load");
  var utxoStatus = byId("utxo-status");
  var utxoResult = byId("utxo-result");
  var utxoError = byId("utxo-error");
  var tipText = byId("tip-text");
  var tipResult = byId("tip-result");
  var tipError = byId("tip-error");

  function error(message) { setText(utxoError, message); show(utxoError); setText(utxoStatus, "Request failed. No numbers were substituted."); }
  function clearError() { hide(utxoError); setText(utxoError, ""); }

  function renderSummary(summary, cached, fetchedAt) {
    var facts = byId("utxo-facts");
    while (facts.firstChild) facts.removeChild(facts.firstChild);
    var items = [
      ["Bitview block height", summary.height],
      ["Bitview block hash", summary.hash],
      ["Source block date", summary.date],
      ["Unspent outputs", summary.count.toLocaleString("en-US")],
      ["BTC in those outputs", summary.supply.toLocaleString("en-US", { maximumFractionDigits: 8 })],
      ["Grouped by", summary.grouped_by]
    ];
    items.forEach(function (item) {
      var row = document.createElement("div");
      appendText(row, "dt", item[0]);
      appendText(row, "dd", item[1], item[0] === "Bitview block hash" ? "hash" : "");
      facts.appendChild(row);
    });
    var body = document.querySelector("#origins-table tbody");
    while (body.firstChild) body.removeChild(body.firstChild);
    summary.top.forEach(function (row) {
      var tr = document.createElement("tr");
      appendText(tr, "th", row.height).setAttribute("scope", "row");
      appendText(tr, "td", row.count.toLocaleString("en-US"), "num");
      appendText(tr, "td", row.supply.toLocaleString("en-US", { maximumFractionDigits: 8 }), "num");
      body.appendChild(tr);
    });
    show(utxoResult);
    var prefix = cached ? "Cached summary from " + fetchedAt + ". " : "Requested at " + fetchedAt + ". ";
    setText(utxoStatus, prefix + "Bitview reports block " + summary.height + " (source date " + summary.date + "). These figures come from that one snapshot, not from the chain tip. Data: Bitview (bitview.space), CC BY 4.0; derived rows shown here.");
  }

  function cacheSummary(summary) {
    var compact = {
      height: summary.height, hash: summary.hash, date: summary.date,
      count: summary.count, supply: summary.supply, fetchedAt: Date.now()
    };
    U.writeCache(storage, LIVE_KEY, compact);
  }

  function cacheToSummary(cached) {
    return {
      height: cached.height, hash: cached.hash, date: cached.date,
      count: cached.count, supply: cached.supply, grouped_by: "creation height, not denomination",
      top: []
    };
  }

  var cachedLive = U.readCache(storage, LIVE_KEY, live.cache_seconds * 1000, Date.now());
  if (cachedLive && Number.isSafeInteger(cachedLive.height) && typeof cachedLive.hash === "string") {
    var cachedSummary = cacheToSummary(cachedLive);
    var facts = byId("utxo-facts");
    while (facts.firstChild) facts.removeChild(facts.firstChild);
    [["Bitview block height", cachedLive.height], ["Bitview block hash", cachedLive.hash],
     ["Source block date", cachedLive.date], ["Unspent outputs", cachedLive.count.toLocaleString("en-US")],
     ["BTC in those outputs", cachedLive.supply.toLocaleString("en-US", { maximumFractionDigits: 8 })],
     ["Creation-height rows", "Not cached; request again to recalculate"]].forEach(function (item) {
      var row = document.createElement("div");
      appendText(row, "dt", item[0]);
      appendText(row, "dd", item[1]);
      facts.appendChild(row);
    });
    show(utxoResult);
    var tbody = document.querySelector("#origins-table tbody");
    while (tbody.firstChild) tbody.removeChild(tbody.firstChild);
    setText(utxoStatus, "Cached summary from " + new Date(cachedLive.fetchedAt).toISOString() + ". No request was made on page load. Press Refresh to download the response again and rebuild creation-height rows.");
    if (liveButton) liveButton.textContent = "Refresh UTXO summary (~" + Math.round(live.approximate_bytes_checked / 1000000) + " MB)";
  } else if (cachedLive) {
    if (storage) { try { storage.removeItem(LIVE_KEY); } catch (error) { /* ignore */ } }
  }

  function readResponse(response, maxBytes) {
    var declared = response.headers && response.headers.get("content-length");
    if (declared && Number(declared) > maxBytes) return Promise.reject(new Error("Response exceeds the safe size limit."));
    if (!response.body || !response.body.getReader) return Promise.reject(new Error("Streaming response is unavailable."));
    var reader = response.body.getReader();
    var chunks = [], received = 0;
    function next() {
      return reader.read().then(function (part) {
        if (part.done) return new TextDecoder().decode(concat(chunks, received));
        received += part.value.byteLength;
        if (received > maxBytes) { reader.cancel(); throw new Error("Response exceeded the safe size limit."); }
        chunks.push(part.value);
        return next();
      });
    }
    return next();
  }
  function concat(chunks, length) {
    var out = new Uint8Array(length), at = 0;
    chunks.forEach(function (chunk) { out.set(chunk, at); at += chunk.byteLength; });
    return out;
  }

  function fetchText(url, timeoutSeconds, maxBytes) {
    if (!U || !U.safeUrl(url)) return Promise.reject(new Error("The configured URL is not HTTPS."));
    var controller = typeof AbortController === "function" ? new AbortController() : null;
    var timer = controller ? window.setTimeout(function () { controller.abort(); }, timeoutSeconds * 1000) : null;
    var init = { cache: "no-store", credentials: "omit", redirect: "follow" };
    if (controller) init.signal = controller.signal;
    return window.fetch(url, init).then(function (response) {
      if (!response.ok) throw new Error("Third-party service returned HTTP " + response.status + ".");
      if (maxBytes) return readResponse(response, maxBytes);
      return response.text();
    }).then(function (text) {
      if (timer) window.clearTimeout(timer);
      return text;
    }, function (error) {
      if (timer) window.clearTimeout(timer);
      if (error && error.name === "AbortError") throw new Error("Request timed out.");
      if (error instanceof TypeError) throw new Error("Network, cross-origin or browser policy blocked the request.");
      throw error;
    });
  }

  var busy = false;
  if (liveButton) {
    show(liveButton);
    liveButton.addEventListener("click", function () {
      if (busy) return;
      busy = true;
      liveButton.disabled = true;
      clearError();
      setText(utxoStatus, "Requesting about " + Math.round(live.approximate_bytes_checked / 1000000) + " MB from bitview.space. This is a one-off, deliberate request; please wait.");
      fetchText(live.endpoint, live.request_timeout_seconds, live.max_response_bytes)
        .then(function (text) {
          var payload;
          try { payload = JSON.parse(text); }
          catch (error) { throw new Error("The service did not return valid JSON."); }
          var summary = U.parseUtxoSet(payload);
          cacheSummary(summary);
          renderSummary(summary, false, utcNow());
          liveButton.textContent = "Refresh UTXO summary (~" + Math.round(live.approximate_bytes_checked / 1000000) + " MB)";
        })
        .catch(function (err) { error(err && err.message ? err.message : "The request could not be completed."); })
        .then(function () { busy = false; liveButton.disabled = false; });
    });
  }

  var cachedTip = U.readCache(storage, TIP_KEY, tip.cache_seconds * 1000, Date.now());
  if (cachedTip && Number.isSafeInteger(cachedTip.height)) {
    show(tipResult);
    setText(tipText, "Cached chain-tip height " + cachedTip.height + " from " + new Date(cachedTip.fetchedAt).toISOString() + ". Separate observation; it does not update the UTXO summary.");
  }
  if (tipButton) {
    show(tipButton);
    tipButton.addEventListener("click", function () {
      hide(tipError);
      setText(tipText, "Checking the small chain-tip endpoint...");
      show(tipResult);
      fetchText(tip.endpoint, tip.request_timeout_seconds, 0).then(function (text) {
        var height = U.parseTipHeight(text);
        U.writeCache(storage, TIP_KEY, { height: height, fetchedAt: Date.now() });
        setText(tipText, "Chain-tip height " + height + " at " + utcNow() + ". This is a separate service and observation; it does not update the UTXO histogram or the Bitview snapshot.");
      }).catch(function (err) {
        setText(tipError, err && err.message ? err.message : "Chain-tip check failed.");
        show(tipError);
        setText(tipText, "No chain-tip value was obtained.");
      });
    });
  }

  // Local, exact-address tag lookup. No network request is made.
  var tagForm = byId("tag-form");
  var tagInput = byId("tag-address");
  var tagResult = byId("tag-result");
  if (tagForm && tagInput && tagResult && U && tagData && Array.isArray(tagData.tags)) {
    show(tagForm);
    function renderTagResult(result) {
      while (tagResult.firstChild) tagResult.removeChild(tagResult.firstChild);
      if (result.status === "invalid") {
        appendText(tagResult, "strong", "Invalid input. ");
        appendText(tagResult, "span", result.reason + " No query was sent anywhere.");
        return;
      }
      if (result.status === "no-match") {
        appendText(tagResult, "strong", "No exact match in this eight-address historical snapshot. ");
        appendText(tagResult, "span", "This does not mean the address is unowned, unsanctioned, inactive or unspent. Other snapshots and official lists may disagree.");
        return;
      }
      appendText(tagResult, "strong", result.matches.length + " matching claim" + (result.matches.length === 1 ? "" : "s") + " in the pinned snapshot. ");
      appendText(tagResult, "span", "Address-associated claims only; not proof of UTXO ownership or identity.");
      result.matches.forEach(function (tag) {
        var box = appendText(tagResult, "div", "", "match");
        appendText(box, "code", tag.address);
        var dl = document.createElement("dl");
        [["Label", tag.label], ["Category", tag.category || "not stated"],
         ["TagPack lastmod", tag.lastmod || "not stated"],
         ["TagPack confidence", tag.confidence || "not stated"],
         ["Claim scope", tag.is_cluster_definer ? "TagPack marks this address as cluster-defining" : "Address tag only; no cluster claim"],
         ["Conflict", tag.conflict ? "Conflicting claims present — review every source" : "No conflict in this snapshot"]].forEach(function (pair) {
          appendText(dl, "dt", pair[0]);
          appendText(dl, "dd", pair[1]);
        });
        box.appendChild(dl);
        var p = document.createElement("p");
        appendText(p, "span", "Primary source: ");
        appendLink(p, tag.source, tag.source);
        appendText(p, "span", " · Pinned TagPack: ");
        appendLink(p, tag.pack_url, tag.pack_url);
        box.appendChild(p);
      });
    }
    tagForm.addEventListener("submit", function (event) {
      event.preventDefault();
      U.lookupTags(tagData.tags, tagInput.value).then(renderTagResult);
    });
  }
})();

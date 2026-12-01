/* The Vigilance — pure validation helpers for the Bitcoin UTXO view.
   Loaded by every page, but only used on bitcoin.html. No dependencies.
   Exposed as window.VigilanceUtxo for the browser and as a CommonJS module for
   node --test. All functions treat external input as untrusted. */
(function (root, factory) {
  var api = factory(root);
  if (typeof module === "object" && module.exports) module.exports = api;
  if (root) root.VigilanceUtxo = api;
})(typeof globalThis !== "undefined" ? globalThis : this, function (root) {
  "use strict";

  var BASE58 = "123456789ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz";
  var BECH32 = "qpzry9x8gf2tvdw0s3jn54khce6mua7l";
  var MAX_HEIGHT = 2100000;

  function polymod(values) {
    var generators = [0x3B6A57B2, 0x26508E6D, 0x1EA119FA, 0x3D4233DD, 0x2A1462B3];
    var chk = 1;
    for (var i = 0; i < values.length; i++) {
      var top = chk >>> 25;
      chk = ((chk & 0x1FFFFFF) << 5) ^ values[i];
      for (var j = 0; j < 5; j++) if ((top >>> j) & 1) chk ^= generators[j];
    }
    return chk >>> 0;
  }

  function convertBits(data, from, to, pad) {
    var acc = 0, bits = 0, out = [], max = (1 << to) - 1;
    for (var i = 0; i < data.length; i++) {
      var v = data[i];
      if (!Number.isInteger(v) || v < 0 || v >= (1 << from)) throw new Error("invalid address data");
      acc = (acc << from) | v;
      bits += from;
      while (bits >= to) { bits -= to; out.push((acc >>> bits) & max); }
    }
    if (pad && bits) out.push((acc << (to - bits)) & max);
    if (!pad && (bits >= from || ((acc << (to - bits)) & max))) throw new Error("invalid address padding");
    return out;
  }

  function bech32Values(text) {
    var values = [];
    for (var i = 0; i < text.length; i++) {
      var at = BECH32.indexOf(text.charAt(i));
      if (at === -1) throw new Error("invalid bech32 character");
      values.push(at);
    }
    return values;
  }

  function validWitness(address) {
    var lower = address.toLowerCase();
    if (address !== lower && address !== address.toUpperCase()) return false;
    if (!/^bc1[02-9ac-hj-np-z]{11,71}$/.test(lower)) return false;
    var values = bech32Values(lower.slice(3));
    var hrp = [];
    for (var i = 0; i < 2; i++) { hrp.push("bc".charCodeAt(i) >>> 5); }
    hrp.push(0);
    for (var k = 0; k < 2; k++) { hrp.push("bc".charCodeAt(k) & 31); }
    var version = values[0];
    var expected = version === 0 ? 1 : 0x2BC830A3;
    if (polymod(hrp.concat(values)) !== expected) return false;
    if (version > 16) return false;
    var program = convertBits(values.slice(1, -6), 5, 8, false);
    if (version === 0 && program.length !== 20 && program.length !== 32) return false;
    if (version === 1 && program.length !== 32) return false;
    return program.length > 0;
  }

  function sha256(bytes) {
    var subtle = root && root.crypto && root.crypto.subtle;
    if (!subtle) return Promise.reject(new Error("SHA-256 unavailable in this context"));
    return subtle.digest("SHA-256", bytes).then(function (first) {
      return subtle.digest("SHA-256", first);
    });
  }

  function validBase58(address) {
    if (!/^[1-9A-HJ-NP-Za-km-z]{26,35}$/.test(address)) return Promise.resolve(false);
    var n = 0n;
    for (var i = 0; i < address.length; i++) {
      var at = BASE58.indexOf(address.charAt(i));
      if (at < 0) return Promise.resolve(false);
      n = n * 58n + BigInt(at);
    }
    var hex = n.toString(16);
    if (hex.length % 2) hex = "0" + hex;
    var body = new Uint8Array(hex.length / 2);
    for (var j = 0; j < body.length; j++) body[j] = parseInt(hex.slice(j * 2, j * 2 + 2), 16);
    var leading = address.length - address.replace(/^1+/, "").length;
    var raw = new Uint8Array(leading + body.length);
    for (var z = 0; z < leading; z++) raw[z] = 0;
    raw.set(body, leading);
    if (raw.length !== 25) return Promise.resolve(false);
    var prefix = raw.slice(0, 21);
    var checksum = raw.slice(21);
    return sha256(prefix).then(function (doubleHash) {
      var digest = new Uint8Array(doubleHash);
      if (digest.length < 4) return false;
      for (var k = 0; k < 4; k++) if (digest[k] !== checksum[k]) return false;
      return prefix[0] === 0 || prefix[0] === 5;
    }).catch(function () { return false; });
  }

  function validateBitcoinAddress(value) {
    var input = typeof value === "string" ? value.trim() : "";
    if (!input) return Promise.resolve({ ok: false, reason: "Enter a mainnet Bitcoin address.", value: "" });
    if (input.length > 90) return Promise.resolve({ ok: false, reason: "Address is too long.", value: input });
    if (/^bc1/i.test(input)) {
      var normalized = input.toLowerCase();
      try {
        if (validWitness(input)) return Promise.resolve({ ok: true, value: normalized, type: "bech32" });
        return Promise.resolve({ ok: false, reason: "Invalid mainnet witness address or checksum.", value: normalized });
      } catch (error) {
        return Promise.resolve({ ok: false, reason: "Invalid mainnet witness address or checksum.", value: normalized });
      }
    }
    return validBase58(input).then(function (ok) {
      return ok ? { ok: true, value: input, type: "base58" }
                : { ok: false, reason: "Invalid mainnet Base58Check address or checksum.", value: input };
    });
  }

  function lookupTags(tags, value) {
    return validateBitcoinAddress(value).then(function (checked) {
      if (!checked.ok) return { status: "invalid", reason: checked.reason, matches: [] };
      var matches = [];
      for (var i = 0; i < tags.length; i++) {
        var tag = tags[i];
        if (tag && typeof tag.address === "string" && tag.address === checked.value) matches.push(tag);
      }
      return matches.length ? { status: "match", value: checked.value, matches: matches }
                            : { status: "no-match", value: checked.value, matches: [] };
    });
  }

  function safeNumber(value, max) {
    return typeof value === "number" && Number.isFinite(value) && value >= 0 && value <= max;
  }

  function safeDate(value) {
    if (typeof value !== "string" || !/^\d{4}-\d{2}-\d{2}$/.test(value)) return false;
    var date = new Date(value + "T00:00:00Z");
    return !Number.isNaN(date.getTime()) && date.toISOString().slice(0, 10) === value;
  }

  function safeUrl(value) {
    if (typeof value !== "string" || !/^https:\/\//i.test(value)) return null;
    try { var url = new URL(value); return url.protocol === "https:" ? url.href : null; }
    catch (error) { return null; }
  }

  function parseUtxoSet(payload) {
    if (!payload || typeof payload !== "object" || Array.isArray(payload)) throw new Error("Expected a JSON object.");
    if (!Number.isInteger(payload.height) || payload.height < 0 || payload.height > MAX_HEIGHT) throw new Error("Unexpected block height.");
    if (typeof payload.hash !== "string" || !/^[0-9a-f]{64}$/.test(payload.hash)) throw new Error("Unexpected block hash.");
    if (!safeDate(payload.date)) throw new Error("Unexpected block date.");
    if (!Number.isSafeInteger(payload.count) || payload.count < 0) throw new Error("Unexpected output count.");
    if (!safeNumber(payload.supply, 21000000)) throw new Error("Unexpected BTC supply.");
    var origins = payload.origins;
    if (!origins || typeof origins !== "object" || !Array.isArray(origins.count) || !Array.isArray(origins.supply)) {
      throw new Error("Missing creation-height arrays.");
    }
    if (origins.count.length !== payload.height + 1 || origins.supply.length !== payload.height + 1) {
      throw new Error("Creation-height arrays do not match the block height.");
    }
    var countSum = 0, supplySum = 0, tops = [];
    for (var i = 0; i <= payload.height; i++) {
      var c = origins.count[i], s = origins.supply[i];
      if (!Number.isSafeInteger(c) || c < 0 || !safeNumber(s, 21000000)) throw new Error("Invalid creation-height row at " + i + ".");
      countSum += c;
      if (!Number.isSafeInteger(countSum)) throw new Error("Creation-height counts overflow.");
      supplySum += s;
      if (i < 4000 || s > 0) tops.push({ height: i, count: c, supply: s });
    }
    if (countSum !== payload.count) throw new Error("Creation-height counts do not equal the reported total.");
    if (Math.abs(supplySum - payload.supply) > 0.01) throw new Error("Creation-height supply does not equal the reported total.");
    tops.sort(function (a, b) { return b.supply - a.supply || a.height - b.height; });
    return {
      height: payload.height, hash: payload.hash, date: payload.date,
      count: payload.count, supply: payload.supply,
      countSum: countSum, supplySum: supplySum,
      top: tops.slice(0, 8),
      grouped_by: "creation height, not denomination"
    };
  }

  function parseTipHeight(text) {
    var value = typeof text === "string" ? text.trim() : "";
    if (!/^\d{1,7}$/.test(value)) throw new Error("Unexpected chain-tip response.");
    var height = Number(value);
    if (!Number.isInteger(height) || height < 0 || height > MAX_HEIGHT) throw new Error("Unexpected chain-tip height.");
    return height;
  }

  function readCache(storage, key, maxAgeMs, now) {
    if (!storage) return null;
    try {
      var raw = storage.getItem(key);
      if (!raw) return null;
      var cached = JSON.parse(raw);
      if (!cached || !safeNumber(cached.fetchedAt, Number.MAX_SAFE_INTEGER)) return null;
      if (now - cached.fetchedAt > maxAgeMs || cached.fetchedAt > now + 60000) return null;
      return cached;
    } catch (error) { return null; }
  }

  function writeCache(storage, key, value) {
    if (!storage) return false;
    try { storage.setItem(key, JSON.stringify(value)); return true; }
    catch (error) { return false; }
  }

  return {
    validateBitcoinAddress: validateBitcoinAddress,
    lookupTags: lookupTags,
    parseUtxoSet: parseUtxoSet,
    parseTipHeight: parseTipHeight,
    readCache: readCache,
    writeCache: writeCache,
    safeUrl: safeUrl,
    MAX_HEIGHT: MAX_HEIGHT
  };
});

// node --test tests/test_utxo.js — Node built-ins only.
"use strict";
const test = require("node:test");
const assert = require("node:assert/strict");
const U = require("../assets/utxo.js");

function payload(overrides = {}) {
  return Object.assign({
    height: 3,
    hash: "00000000000000000001ecf107161f2f79b0c52e0a159fd9b837c744f58f7f4f",
    date: "2026-12-01",
    count: 3,
    supply: 51.5,
    origins: { count: [0, 1, 1, 1], supply: [0, 50, 1, 0.5] }
  }, overrides);
}

test("parseUtxoSet accepts a coherent creation-height response", () => {
  const parsed = U.parseUtxoSet(payload());
  assert.equal(parsed.height, 3);
  assert.equal(parsed.count, 3);
  assert.equal(parsed.countSum, 3);
  assert.equal(parsed.supplySum, 51.5);
  assert.equal(parsed.grouped_by, "creation height, not denomination");
  assert.deepEqual(parsed.top.slice(0, 2).map(r => r.height), [1, 2]);
});

test("parseUtxoSet rejects malformed, spoofed and hostile payloads", () => {
  const cases = [
    null, [], "text",
    payload({ height: -1 }),
    payload({ height: 3000000 }),
    payload({ hash: "<img src=x onerror=alert(1)>" }),
    payload({ hash: "Z".repeat(64) }),
    payload({ date: "2026-13-45" }),
    payload({ count: 4 }),
    payload({ count: 1.5 }),
    payload({ supply: -1 }),
    payload({ supply: Infinity }),
    payload({ supply: "51.5" }),
    payload({ origins: null }),
    payload({ origins: { count: [1, 1], supply: [0, 50, 1, 0.5] } }),
    payload({ origins: { count: [0, 1, 1, -1], supply: [0, 50, 1, 0.5] } }),
    payload({ origins: { count: [0, 1, 1, NaN], supply: [0, 50, 1, 0.5] } }),
    payload({ origins: { count: [0, 1, 1, 1], supply: [0, 50, 1, 2] } }),
    payload({ origins: { count: [0, 1, 1, 1], supply: [0, 50, 1] } })
  ];
  for (const bad of cases) assert.throws(() => U.parseUtxoSet(bad));
});

test("parseUtxoSet handles a sparse hostile array without skipping holes", () => {
  const sparse = payload();
  sparse.origins.count = Array(4);
  sparse.origins.count[0] = 0;
  assert.throws(() => U.parseUtxoSet(sparse));
});

test("parseTipHeight accepts only a bounded integer string", () => {
  assert.equal(U.parseTipHeight("978264\n"), 978264);
  for (const bad of ["", "12.5", "-1", "<script>", "99999999", null, {}]) {
    assert.throws(() => U.parseTipHeight(bad));
  }
});

test("address validation checks Base58Check, bech32 checksums and mainnet network", async () => {
  const good = [
    "1Kr6QSydW9bFQG1mXiPNNu6WpJGmUa9i1g",
    "3JZq4atUahhuA9rLhXLMhhTo133J9rF97j",
    "1Archive1n2C579dMsAu3iC6tWzuQJz8dN",
    "bc1qgdjqv0av3q56jvd82tkdjpy7gdp9ut8tlqmgrpmv24sq90ecnvqqjwvw97",
    "bc1qw508d6qejxtdg4y5r3zarvary0c5xw7kv8f3t4",
    "BC1QW508D6QEJXTDG4Y5R3ZARVARY0C5XW7KV8F3T4"
  ];
  for (const address of good) {
    const result = await U.validateBitcoinAddress(address);
    assert.equal(result.ok, true, address);
  }
  const bad = [
    "", "   ", "1Kr6QSydW9bFQG1mXiPNNu6WpJGmUa9i1h", "<img src=x>",
    "tb1qw508d6qejxtdg4y5r3zarvary0c5xw7kxpjzsx",
    "Bc1qw508d6qejxtdg4y5r3zarvary0c5xw7kv8f3t4",
    "0x742d35Cc6634C0532925a3b844Bc454e4438f44e"
  ];
  for (const address of bad) {
    const result = await U.validateBitcoinAddress(address);
    assert.equal(result.ok, false, address);
  }
});

test("lookup is exact, local and reports unknown rather than unowned", async () => {
  const tags = [{
    address: "1Kr6QSydW9bFQG1mXiPNNu6WpJGmUa9i1g",
    label: "bitfinex BTC hot wallet",
    source: "https://github.com/bitfinexcom/pub/blob/main/wallets.txt",
    lastmod: "2022-12-12"
  }];
  const hit = await U.lookupTags(tags, " 1Kr6QSydW9bFQG1mXiPNNu6WpJGmUa9i1g ");
  assert.equal(hit.status, "match");
  assert.equal(hit.matches.length, 1);
  const miss = await U.lookupTags(tags, "1Archive1n2C579dMsAu3iC6tWzuQJz8dN");
  assert.equal(miss.status, "no-match");
  assert.ok(!JSON.stringify(miss).match(/unowned/));
  const bad = await U.lookupTags(tags, "1Kr6QSydW9bFQG1mXiPNNu6WpJGmUa9i1h");
  assert.equal(bad.status, "invalid");
});

test("cache helpers tolerate full, expired and hostile browser storage", () => {
  const store = {
    data: {},
    getItem(k) { return this.data[k] || null; },
    setItem(k, v) { this.data[k] = v; }
  };
  U.writeCache(store, "k", { fetchedAt: 1000, height: 5 });
  assert.equal(U.readCache(store, "k", 2000, 2500).height, 5);
  assert.equal(U.readCache(store, "k", 2000, 4000), null);
  store.data.bad = "{not json";
  assert.equal(U.readCache(store, "bad", 2000, 2500), null);
  assert.equal(U.readCache(null, "k", 2000, 2500), null);
});

test("safeUrl rejects javascript and non-HTTPS values", () => {
  assert.equal(U.safeUrl("javascript:alert(1)"), null);
  assert.equal(U.safeUrl("http://example.com"), null);
  assert.equal(U.safeUrl("https://example.com/a"), "https://example.com/a");
});

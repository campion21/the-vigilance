#!/usr/bin/env python3
"""Build the small, offline Bitcoin tag snapshot used by the UTXO page.

Only the Python standard library is used. Source YAML is pinned to a GraphSense
commit; this deliberately supports the simple scalar/list TagPack shape used by
the selected packs, not arbitrary YAML. It is a snapshot builder, not an ownership
verifier. Review the cited primary disclosures before changing the selection.
"""
from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import json
from pathlib import Path
import re
import tempfile
import urllib.request

ROOT = Path(__file__).resolve().parents[1]
COMMIT = "507756d2a8ad0a60d148ee2fe56bf559a747f250"
REPO = "https://github.com/graphsense/graphsense-tagpacks"
RAW = f"https://raw.githubusercontent.com/graphsense/graphsense-tagpacks/{COMMIT}"
BASE58 = "123456789ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz"
BECH32 = "qpzry9x8gf2tvdw0s3jn54khce6mua7l"

# Addresses were checked against the cited public primary source on 2026-12-01.
# Do not broaden this list without repeating that review.
SELECTION = {
    "packs/exchange-wallets-bitfinexcom.yaml": [
        "1Kr6QSydW9bFQG1mXiPNNu6WpJGmUa9i1g",
        "3JZq4atUahhuA9rLhXLMhhTo133J9rF97j",
        "bc1qgdjqv0av3q56jvd82tkdjpy7gdp9ut8tlqmgrpmv24sq90ecnvqqjwvw97",
    ],
    "packs/exchange-wallets-kucoin.yaml": [
        "bc1qgrxsrmrhsapvh9addyx6sh8j4rw0sn9xtur9uq",
        "38fJPq4dYGPoJizEUGCL9yWkqg73cJmC2n",
        "bc1q8yja3gw33ngd8aunmfr4hj820adc9nlsv0syvz",
        "bc1q080rkmk3kj86pxvf5nkxecdrw6nrx3zzy9xl7q",
    ],
    "packs/demo.yaml": ["1Archive1n2C579dMsAu3iC6tWzuQJz8dN"],
}


def scalar(value: str):
    value = value.strip()
    if not value:
        return ""
    if value.startswith("'") and value.endswith("'"):
        return value[1:-1].replace("''", "'")
    if value.startswith('"') and value.endswith('"'):
        return json.loads(value)
    if value in ("true", "false"):
        return value == "true"
    if value in ("null", "~"):
        return None
    return value


def parse_tagpack(text: str) -> tuple[dict, list[dict]]:
    """Parse only top-level scalars followed by a flat ``tags:`` list."""
    header: dict = {}
    tags: list[dict] = []
    in_tags = False
    current = None
    for number, raw in enumerate(text.splitlines(), 1):
        if not raw.strip() or raw.lstrip().startswith("#"):
            continue
        indent = len(raw) - len(raw.lstrip(" "))
        line = raw.strip()
        if not in_tags:
            if line == "tags:" and indent == 0:
                in_tags = True
                continue
            if indent != 0 or ":" not in line:
                raise ValueError(f"unsupported TagPack line {number}: {raw}")
            key, value = line.split(":", 1)
            header[key] = scalar(value)
            continue
        if line.startswith("- ") and indent == 0:
            current = {}
            tags.append(current)
            line = line[2:]
            indent = 2
            if not line:
                continue
        if indent != 2 or current is None or ":" not in line:
            raise ValueError(f"unsupported TagPack tag line {number}: {raw}")
        key, value = line.split(":", 1)
        current[key] = scalar(value)
    if not in_tags or not header.get("title") or not header.get("creator"):
        raise ValueError("missing TagPack header or tags")
    return header, tags


def bech32_polymod(values: list[int]) -> int:
    generators = (0x3B6A57B2, 0x26508E6D, 0x1EA119FA, 0x3D4233DD, 0x2A1462B3)
    chk = 1
    for value in values:
        top = chk >> 25
        chk = ((chk & 0x1FFFFFF) << 5) ^ value
        for i, generator in enumerate(generators):
            if (top >> i) & 1:
                chk ^= generator
    return chk


def convert_bits(data: list[int], from_bits: int, to_bits: int, pad: bool) -> list[int]:
    acc = 0
    bits = 0
    result = []
    mask = (1 << to_bits) - 1
    for value in data:
        if value < 0 or value >> from_bits:
            raise ValueError("invalid bech32 data")
        acc = (acc << from_bits) | value
        bits += from_bits
        while bits >= to_bits:
            bits -= to_bits
            result.append((acc >> bits) & mask)
    if pad:
        if bits:
            result.append((acc << (to_bits - bits)) & mask)
    elif bits >= from_bits or ((acc << (to_bits - bits)) & mask):
        raise ValueError("invalid bech32 padding")
    return result


def valid_bitcoin_address(address: str) -> bool:
    """Validate mainnet P2PKH, P2SH, or witness v0/v1 address encoding/checksum."""
    if not isinstance(address, str) or not address or len(address) > 90:
        return False
    if address.startswith(("bc1", "BC1")):
        if address.lower() != address and address.upper() != address:
            return False
        address = address.lower()
        if not re.fullmatch(r"bc1[02-9ac-hj-np-z]{11,71}", address):
            return False
        try:
            values = [BECH32.index(c) for c in address[3:]]
            version = values[0]
            program = convert_bits(values[1:-6], 5, 8, False)
            expected = 1 if version == 0 else 0x2BC830A3
            if bech32_polymod([ord(c) >> 5 for c in "bc"] + [0] +
                              [ord(c) & 31 for c in "bc"] + values) != expected:
                return False
            if version == 0 and len(program) not in (20, 32):
                return False
            if version == 1 and len(program) != 32:
                return False
            if version > 16:
                return False
            return bool(program)
        except (ValueError, IndexError):
            return False
    if not re.fullmatch(rf"[{BASE58}]{{26,35}}", address):
        return False
    number = 0
    for char in address:
        number = number * 58 + BASE58.index(char)
    decoded = number.to_bytes((number.bit_length() + 7) // 8, "big")
    decoded = b"\0" * (len(address) - len(address.lstrip("1"))) + decoded
    if len(decoded) != 25:
        return False
    checksum = hashlib.sha256(hashlib.sha256(decoded[:-4]).digest()).digest()[:4]
    return decoded[0] in (0, 5) and checksum == decoded[-4:]


def fetch_pinned(path: str, cache: Path) -> bytes:
    cache.mkdir(parents=True, exist_ok=True)
    target = cache / COMMIT / path
    target.parent.mkdir(parents=True, exist_ok=True)
    if not target.exists():
        request = urllib.request.Request(f"{RAW}/{path}", headers={"User-Agent": "TheVigilanceTagSnapshot/1.0"})
        with urllib.request.urlopen(request, timeout=60) as response:
            data = response.read()
        target.write_bytes(data)
    return target.read_bytes()


def build_snapshot(cache: Path, checked_on: str) -> dict:
    dt.date.fromisoformat(checked_on)
    license_bytes = fetch_pinned("LICENSE", cache)
    packs = []
    tags = []
    for path, addresses in SELECTION.items():
        raw = fetch_pinned(path, cache)
        header, rows = parse_tagpack(raw.decode("utf-8"))
        inherited = {k: v for k, v in header.items() if k not in ("title", "creator", "description", "tags")}
        by_address = {row.get("address"): row for row in rows}
        pack_url = f"{REPO}/blob/{COMMIT}/{path}"
        digest = hashlib.sha256(raw).hexdigest()
        packs.append({
            "path": path, "url": pack_url, "sha256": digest,
            "title": header["title"], "creator": header["creator"],
            "source": header.get("source"), "lastmod": header.get("lastmod"),
            "source_checked": checked_on,
            "source_check": "The selected addresses appeared in the cited public primary disclosure when checked.",
        })
        for address in addresses:
            row = by_address.get(address)
            if row is None:
                raise ValueError(f"{path}: selected address missing: {address}")
            if row.get("currency", inherited.get("currency")) != "BTC":
                raise ValueError(f"{path}: selected address is not BTC: {address}")
            if not valid_bitcoin_address(address):
                raise ValueError(f"{path}: invalid Bitcoin address: {address}")
            tag = {**inherited, **row}
            for field in ("label", "source"):
                if not tag.get(field):
                    raise ValueError(f"{path}: missing {field} for {address}")
            if not str(tag["source"]).startswith("https://"):
                raise ValueError(f"{path}: source is not HTTPS for {address}")
            if tag.get("lastmod") and not re.fullmatch(r"\d{4}-\d{2}-\d{2}", str(tag["lastmod"])):
                raise ValueError(f"{path}: invalid lastmod for {address}")
            tags.append({
                "address": address,
                "label": tag["label"],
                "currency": "BTC",
                "source": tag["source"],
                "lastmod": tag.get("lastmod"),
                "confidence": tag.get("confidence"),
                "category": tag.get("category"),
                "abuse": tag.get("abuse"),
                "is_cluster_definer": tag.get("is_cluster_definer", False),
                "actor": tag.get("actor"),
                "pack": path,
                "pack_url": pack_url,
                "pack_sha256": digest,
            })
    if len(tags) != 8 or len({t["address"] for t in tags}) != len(tags):
        raise ValueError("the curated snapshot must contain eight distinct addresses")
    # Preserve disagreement rather than silently choosing one label.
    by_address: dict[str, list[dict]] = {}
    for tag in tags:
        by_address.setdefault(tag["address"], []).append(tag)
    for address, claims in by_address.items():
        conflict = len({(c["label"], c["source"]) for c in claims}) > 1
        for claim in claims:
            claim["conflict"] = conflict
    return {
        "schema": 1,
        "generated_at": dt.datetime.now(dt.timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z"),
        "license": "MIT",
        "license_url": f"{REPO}/blob/{COMMIT}/LICENSE",
        "repository": REPO,
        "commit": COMMIT,
        "selection": "Eight Bitcoin address tags selected from three pinned GraphSense Public TagPacks; this is not a complete label set.",
        "source_checked": checked_on,
        "packs": packs,
        "tags": sorted(tags, key=lambda t: (t["address"], t["label"])),
        "limitations": [
            "A tag is a source-identified address-associated claim, not proof of UTXO ownership or a person's identity.",
            "Dates are TagPack lastmod values, not a guarantee that a disclosure or address relationship remains current.",
            "No tag has been joined to the historical distribution or to Bitview's creation-height summary.",
            "No match means absent from this eight-address snapshot; it does not mean unowned or unsanctioned.",
            "The snapshot contains no OFAC status lookup. Check OFAC's current official data separately.",
        ],
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true", help="recompute and compare without writing")
    parser.add_argument("--offline", action="store_true", help="use only pinned files already in the cache")
    parser.add_argument("--cache-dir", type=Path, default=Path(tempfile.gettempdir()) / "opencode" / "graphsense-tagpacks")
    parser.add_argument("--checked-on", default=dt.date.today().isoformat(), help="UTC date of primary-source review (YYYY-MM-DD)")
    parser.add_argument("--output", type=Path, default=ROOT / "data" / "tags.json")
    args = parser.parse_args()
    if args.offline:
        global RAW
        RAW = "offline://pinned-cache"
    snapshot = build_snapshot(args.cache_dir, args.checked_on)
    rendered = json.dumps(snapshot, indent=2, ensure_ascii=False) + "\n"
    if args.check:
        existing = json.loads(args.output.read_text())
        snapshot["generated_at"] = existing.get("generated_at")
        rendered = json.dumps(snapshot, indent=2, ensure_ascii=False) + "\n"
        if args.output.read_text() != rendered:
            raise SystemExit("tag snapshot differs; regenerate and review the diff")
        print(f"tag snapshot OK: {len(snapshot['tags'])} tags at {snapshot['commit']}")
    else:
        args.output.write_text(rendered)
        print(f"wrote {args.output}: {len(snapshot['tags'])} tags at {snapshot['commit']}")


if __name__ == "__main__":
    main()

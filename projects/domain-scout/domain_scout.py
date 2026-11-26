#!/usr/bin/env python3
"""
Domain Scout: ancient-root word mining for tech-brandable domains.
Pipeline:
1. Load 124 candidate words (Greek/Latin/Norse/Sanskrit/etc.) with meanings + themes
2. .com bulk via Verisign RDAP, .dev/.io/.ai via IANA RDAP + DNS-over-HTTPS NS oracle
3. Trademark-clear via USPTO tmsearch (Elasticsearch endpoint behind AWS WAF — runs in-browser)
4. Filter: 0 live US marks, free on at least one .ai/.io/.dev TLD
5. Output: tiered shortlist with registry-verified availability + pricing

Dependencies: requests, Python 3.11+. No API keys required.
"""

import requests, json, time, socket, re
from concurrent.futures import ThreadPoolExecutor, as_completed

S = requests.Session()
S.headers["User-Agent"] = "domain-scout/1.0 (research project — low rate; personal use)"

# --- Registry RDAP / WHOIS / DoH ---

IANA_BOOTSTRAP = "https://data.iana.org/rdap/dns.json"

def load_rdap_endpoints():
    """Map every TLD to its authoritative RDAP base URL (rdap.org trustable NOT)."""
    boot = json.loads(S.get(IANA_BOOTSTRAP, timeout=30).text)
    rdap = {}
    for svc in boot["services"]:
        urls = [u for u in svc[1] if u.startswith("http")]
        for t in svc[0]:
            if urls:
                rdap[t] = urls[0].rstrip("/")
    return rdap

RDAP = load_rdap_endpoints()
# Nine ccTLDs are MISSING from IANA: .io, .me, .co, .sh, .us, .eu, .ie, .gg, .so
# rdap.org returns 404 on ALL of them (!); fall back to port-43 WHOIS
WHOIS_SERVERS = {
    "io": "whois.nic.io", "me": "whois.nic.me", "co": "whois.registry.co",
    "sh": "whois.nic.sh", "us": "whois.nic.us", "eu": "whois.eu",
    "ie": "whois.domainregistry.ie", "gg": "whois.gg", "so": "whois.nic.so",
}

def rdap_check(name, tld):
    """404 = available, 200 = registered. Only callable for IANA-bootstrapped TLDs."""
    url = f"{RDAP[tld]}/domain/{name}.{tld}"
    for _ in range(3):
        try:
            resp = S.get(url, timeout=12)
            if resp.status_code == 404: return "FREE"
            if resp.status_code == 200: return "TAKEN"
        except Exception:
            time.sleep(1)
    return "ERR"

def whois_check(name, tld):
    """Port-43 WHOIS fallback for non-bootstrap TLDs. 'NOT FOUND' = available."""
    server = WHOIS_SERVERS[tld]
    try:
        s = socket.create_connection((server, 43), timeout=12)
        s.sendall(f"{name}.{tld}\r\n".encode())
        raw = b""
        while True:
            try: chunk = s.recv(4096)
            except socket.timeout: break
            if not chunk: break
            raw += chunk
        s.close()
        text = raw.decode("utf-8", "replace")
        if re.search(r"(?i)(not\s*found|no\s*match|no\s*entries|no\s*object|not\s*registered|available)", text):
            return "FREE"
        if re.search(r"(?i)(expir\w{1,3}\s+date|creation\s+date|registrar:|domain\s+status)", text):
            return "TAKEN"
    except Exception:
        pass
    return "UNKNOWN"

def dns_oracle(name, tld):
    """DoH NS check: status=0 + answer = registered, status=3 = NXDOMAIN → likely unregistered.
    Fast bulk oracle; misses registered-but-undelegated names (confirm at registrar)."""
    resp = S.get(
        "https://cloudflare-dns.com/dns-query",
        params={"name": f"{name}.{tld}", "type": "NS"},
        headers={"accept": "application/dns-json"},
        timeout=10,
    )
    data = resp.json()
    if data.get("Status") == 3:
        return "FREE"
    if data.get("Status") == 0 and data.get("Answer"):
        return "TAKEN"
    return "UNKNOWN"

# --- Trademark: REQUIRES a browser session; see tm_screen.js ---

# USPTO tmsearch Elasticsearch endpoint (AWS WAF gated — must run in-browser):
# POST https://tmsearch.uspto.gov/prod-stage-v1-0-0/tmsearch
# Body: {"query":{"bool":{"must":[{"bool":{"should":[
#   {"match_phrase":{"WM":{"query":WORD,"boost":5}}},
#   {"match":{"WM":{"query":WORD,"boost":2}}},
#   {"match_phrase":{"PM":{"query":WORD,"boost":2}}}]}]}}},
#   "size":100,"from":0,"track_total_hits":true}
# Response: hits.hits[].source.{wordmark, alive, currentStatus, goodsAndServices, serialNumber}
# Tech classes: IC 009 (software), IC 042 (SaaS/science), IC 041 (training), IC 037/040 (manufacturing)

# --- Pricing ---
def load_pricing():
    """Porkbun public API (no key): all TLD reg/renew rates."""
    return S.get("https://api.porkbun.com/api/json/v3/pricing/get", timeout=30).json()["pricing"]

# --- Run ---
if __name__ == "__main__":
    print("Domain Scout loaded. See sketches.md / manifest.json for the flow.")
    print("License: CC-0. No warranty. Check EUIPO/WIPO before buying any target.")

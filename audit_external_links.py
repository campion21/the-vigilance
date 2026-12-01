import sys
import urllib.request
import urllib.error
import concurrent.futures
from html.parser import HTMLParser
from pathlib import Path
import json
import time

class LinkParser(HTMLParser):
    def __init__(self):
        super().__init__()
        self.links = set()

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        href = attrs.get("href")
        if href and href.startswith(("http://", "https://")):
            self.links.add(href)

def check_link(url, timeout=10):
    headers = {"User-Agent": "Mozilla/5.0 (VigilanceLinkAudit/1.0)"}
    # Try HEAD first
    try:
        req = urllib.request.Request(url, method="HEAD", headers=headers)
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return url, resp.status, "HEAD", resp.geturl()
    except Exception:
        # Fallback to GET
        try:
            req = urllib.request.Request(url, method="GET", headers=headers)
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                return url, resp.status, "GET", resp.geturl()
        except urllib.error.HTTPError as e:
            return url, e.code, "HTTP_ERROR", url
        except Exception as e:
            return url, str(e), "EXCEPTION", url

def main():
    root = Path(".")
    # Ensure we cover all 50 HTML pages
    html_files = sorted(list(root.glob("**/*.html")))
    unique_links = set()
    for f in html_files:
        parser = LinkParser()
        parser.feed(f.read_text())
        unique_links.update(parser.links)

    results = {}
    with concurrent.futures.ThreadPoolExecutor(max_workers=10) as executor:
        future_to_url = {executor.submit(check_link, url): url for url in sorted(unique_links)}
        for future in concurrent.futures.as_completed(future_to_url):
            url, status, method, final_url = future.result()

            classification = "unresolved"
            if isinstance(status, int):
                if 200 <= status < 400:
                    classification = "ok"
                elif status in (404, 410):
                    classification = "dead"
                elif status in (403, 429, 401):
                    classification = "blocked"

            results[url] = {
                "status": status,
                "method": method,
                "classification": classification,
                "final_url": final_url if final_url != url else None
            }

    # Deterministic sort by URL
    sorted_urls = sorted(results.keys())
    all_results = {url: results[url] for url in sorted_urls}

    dead = {url: res for url, res in all_results.items() if res["classification"] == "dead"}
    blocked = {url: res for url, res in all_results.items() if res["classification"] == "blocked"}
    unresolved = {url: res for url, res in all_results.items() if res["classification"] == "unresolved"}

    report = {
        "summary": {
            "total_links": len(unique_links),
            "pages_scanned": len(html_files),
            "ok": sum(1 for res in results.values() if res["classification"] == "ok"),
            "dead": len(dead),
            "blocked": len(blocked),
            "unresolved": len(unresolved)
        },
        "dead": dead,
        "blocked": blocked,
        "unresolved": unresolved,
        "all": all_results
    }

    with open("EXTERNAL_LINK_AUDIT.json", "w") as f:
        json.dump(report, f, indent=2)

    print(f"Audit complete: {len(unique_links)} links from {len(html_files)} pages.")
    print(f"Summary: {report['summary']['ok']} ok, {len(dead)} dead, {len(blocked)} blocked, {len(unresolved)} unresolved.")

if __name__ == "__main__":
    main()

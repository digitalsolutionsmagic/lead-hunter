"""Collect matching freelance/crypto posts from Reddit RSS. Standard library only."""
import json, os, re, sys, time, urllib.request, xml.etree.ElementTree as ET
from datetime import datetime, timezone

SUBS = ["forhire", "slavelabour", "Web3Jobs"]
KEYWORDS = ["automation", "script", "python", "data", "csv", "excel", "scraping", "ai", "bot", "notion"]
KW = re.compile(r"\b(" + "|".join(KEYWORDS) + r")(?:s|ting)?\b", re.I)
TAG = re.compile(r"^\s*\[\s*(hiring|task)\s*\]", re.I)
UA = "python:lead-hunter:1.0 (by /u/digitalsolutionsmagic)"
NS = {"a": "http://www.w3.org/2005/Atom"}
LEADS = "leads.md"


def fetch(sub):
    url = f"https://www.reddit.com/r/{sub}/new/.rss?limit=100"
    for attempt in range(3):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": UA})
            with urllib.request.urlopen(req, timeout=30) as r:
                return ET.fromstring(r.read())
        except Exception as e:
            print(f"r/{sub} attempt {attempt + 1}: {e}", file=sys.stderr)
            time.sleep(20 * (attempt + 1))
    return None


def matches(root, sub, seen):
    for entry in root.findall("a:entry", NS):
        title = " ".join((entry.findtext("a:title", "", NS)).split())
        link_el = entry.find("a:link", NS)
        link = link_el.get("href", "") if link_el is not None else ""
        body = re.sub(r"<[^>]+>", " ", entry.findtext("a:content", "", NS))
        if not link.startswith("https://www.reddit.com/") or link in seen:
            continue
        if TAG.match(title) and KW.search(title + " " + body):
            seen.add(link)
            yield sub, title, link


def clean(text):
    # Titles are untrusted: stop @mentions and markdown/HTML from rendering.
    text = re.sub(r"([\\`*_\[\]<>|#])", r"\\\1", text)
    return text.replace("@", "@\u200b")


def open_issue(lines, count, date):
    repo, token = os.environ.get("GITHUB_REPOSITORY"), os.environ.get("GITHUB_TOKEN")
    if not (repo and token):
        print("No GitHub token, skipping issue.")
        return
    payload = {"title": f"{count} new leads - {date}", "body": "\n".join(lines)[:60000],
               "assignees": [repo.split("/")[0]]}
    req = urllib.request.Request(
        f"https://api.github.com/repos/{repo}/issues", data=json.dumps(payload).encode(),
        headers={"Authorization": f"Bearer {token}", "Accept": "application/vnd.github+json", "User-Agent": UA})
    urllib.request.urlopen(req, timeout=30).close()


def main():
    old = open(LEADS, encoding="utf-8").read() if os.path.exists(LEADS) else "# Leads\n"
    seen = set(re.findall(r"\((https://www\.reddit\.com/[^)\s]+)\)", old))
    found, ok = [], 0
    for sub in SUBS:
        root = fetch(sub)
        if root is not None:
            ok += 1
            found += matches(root, sub, seen)
        time.sleep(10)
    print(f"feeds read: {ok}/{len(SUBS)}, new leads: {len(found)}")
    if found:
        date = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
        lines = [f"- {date} | r/{s} | {clean(t)} | [open]({u})" for s, t, u in found]
        open_issue(lines, len(found), date)
        with open(LEADS, "w", encoding="utf-8") as f:
            f.write(old.rstrip("\n") + "\n" + "\n".join(lines) + "\n")
    if ok == 0:
        sys.exit("All feeds failed (Reddit may be blocking this runner).")


if __name__ == "__main__":
    main()

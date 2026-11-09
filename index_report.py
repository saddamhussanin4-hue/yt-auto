"""Weekly indexing report for Paisa Smart.
Checks every post/page URL with the Search Console URL Inspection API,
remembers results in index_state.json, and opens a GitHub issue with the report.
"""
import os, json, datetime, collections, requests
from google.oauth2.credentials import Credentials
from googleapiclient.discovery import build

E = os.environ
SITE = "https://paisasmartpk.blogspot.com/"
DAILY_LIMIT = 1800          # API allows 2000 inspections/day per site
RECHECK_INDEXED_DAYS = 30   # already-indexed URLs are rechecked monthly

creds = Credentials(None, refresh_token=E["BLOGGER_REFRESH_TOKEN"], token_uri="https://oauth2.googleapis.com/token",
                    client_id=E["CLIENT_ID"], client_secret=E["CLIENT_SECRET"])
blogger = build("blogger", "v3", credentials=creds)
sc = build("searchconsole", "v1", credentials=creds)

# 1. All live URLs
urls = {}
req = blogger.posts().list(blogId=E["BLOG_ID"], maxResults=500, fetchBodies=False, status="LIVE")
while req is not None:
    res = req.execute()
    for p in res.get("items", []):
        urls[p["url"].replace("http://", "https://")] = p.get("published", "")
    req = blogger.posts().list_next(req, res)
for p in blogger.pages().list(blogId=E["BLOG_ID"], status=["LIVE"]).execute().get("items", []):
    urls[p["url"].replace("http://", "https://")] = p.get("published", "")
urls[SITE] = ""

# 2. Inspect (skip recently confirmed indexed URLs)
try:
    state = json.load(open("index_state.json"))
except Exception:
    state = {}
now = datetime.datetime.utcnow()
def due(u):
    s = state.get(u)
    if not s:
        return True
    if s["verdict"] != "PASS":
        return True
    return (now - datetime.datetime.fromisoformat(s["checked"])).days >= RECHECK_INDEXED_DAYS

todo = sorted([u for u in urls if due(u)], key=lambda u: urls[u], reverse=True)[:DAILY_LIMIT]
errors = 0
for u in todo:
    try:
        r = sc.urlInspection().index().inspect(body={"inspectionUrl": u, "siteUrl": SITE}).execute()
        ir = r["inspectionResult"]["indexStatusResult"]
        state[u] = {"verdict": ir.get("verdict", "UNKNOWN"), "coverage": ir.get("coverageState", "Unknown"),
                    "lastCrawl": ir.get("lastCrawlTime", ""), "checked": now.isoformat(timespec="seconds")}
    except Exception as e:
        errors += 1
        print("Inspect fail:", u, str(e)[:150])
        if errors >= 20:
            print("Too many errors, stopping inspections")
            break
for u in list(state):
    if u not in urls:
        del state[u]
json.dump(state, open("index_state.json", "w"), indent=1, sort_keys=True)

# 3. Search performance (last 7 days, data lags ~3 days)
end = (now - datetime.timedelta(days=3)).date()
start = end - datetime.timedelta(days=6)
perf = {"clicks": 0, "impressions": 0}
top = []
try:
    tot = sc.searchanalytics().query(siteUrl=SITE, body={"startDate": str(start), "endDate": str(end)}).execute()
    for row in tot.get("rows", []):
        perf = {"clicks": row["clicks"], "impressions": row["impressions"]}
    q = sc.searchanalytics().query(siteUrl=SITE, body={"startDate": str(start), "endDate": str(end),
                                   "dimensions": ["query"], "rowLimit": 10}).execute()
    top = [(r["keys"][0], r["clicks"], r["impressions"]) for r in q.get("rows", [])]
except Exception as e:
    print("Performance fetch fail:", str(e)[:150])

# 4. Report
total = len(urls)
indexed = [u for u in urls if state.get(u, {}).get("verdict") == "PASS"]
not_indexed = [u for u in urls if u in state and state[u]["verdict"] != "PASS"]
unchecked = total - len(indexed) - len(not_indexed)
reasons = collections.Counter(state[u]["coverage"] for u in not_indexed)
pct = round(100 * len(indexed) / total) if total else 0

lines = [f"## Paisa Smart indexing report ({now.date()})", "",
         f"**Indexed: {len(indexed)} / {total} ({pct}%)**  |  Not indexed: {len(not_indexed)}  |  Not checked yet: {unchecked}", "",
         f"**Google Search, {start} to {end}:** {perf['clicks']} clicks, {perf['impressions']} impressions", ""]
if reasons:
    lines += ["### Why pages are not indexed", ""] + [f"- {k}: {v}" for k, v in reasons.most_common()] + [""]
if not_indexed:
    lines += ["### Request indexing for these first (newest 10)",
              "Search Console > URL inspection > paste URL > Request indexing (about 10 per day allowed).", ""]
    for u in sorted(not_indexed, key=lambda u: urls[u], reverse=True)[:10]:
        lines.append(f"- {u}")
    lines.append("")
if top:
    lines += ["### Top search queries", ""] + [f"- {k}: {c} clicks, {i} impressions" for k, c, i in top] + [""]
warn = []
if total > 60 and pct < 20:
    warn.append("Very low index rate. Google may be treating the volume as low value. Consider lowering posts per day.")
if reasons.get("Crawled - currently not indexed", 0) > 0.5 * max(1, len(not_indexed)):
    warn.append("Most unindexed pages are 'Crawled - currently not indexed', which usually signals a content quality or volume issue, not a technical one.")
if warn:
    lines += ["### Warnings", ""] + [f"- {w}" for w in warn] + [""]
report = "\n".join(lines)
print(report)
open("INDEX_REPORT.md", "w").write(report)

# 5. GitHub issue (GitHub emails you about new issues)
gh = E.get("GITHUB_TOKEN")
repo = E.get("GITHUB_REPOSITORY")
if gh and repo:
    h = {"Authorization": f"Bearer {gh}", "Accept": "application/vnd.github+json"}
    requests.post(f"https://api.github.com/repos/{repo}/issues", headers=h, timeout=30,
                  json={"title": f"Indexing report {now.date()}: {len(indexed)}/{total} indexed", "body": report})

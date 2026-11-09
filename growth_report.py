"""Weekly growth report: YouTube, blog, Google Search, Facebook and automation health.
Posts a GitHub issue (GitHub emails you) and keeps last week's numbers in growth_state.json.
"""
import os, json, datetime, collections, requests
from google.oauth2.credentials import Credentials
from googleapiclient.discovery import build

E = os.environ
SITE = "https://paisasmartpk.blogspot.com/"
now = datetime.datetime.utcnow()
week_ago = now - datetime.timedelta(days=7)

def cred(token):
    return Credentials(None, refresh_token=token, token_uri="https://oauth2.googleapis.com/token",
                       client_id=E["CLIENT_ID"], client_secret=E["CLIENT_SECRET"])

try:
    prev = json.load(open("growth_state.json"))
except Exception:
    prev = {}
cur, lines, problems = {}, [], []

def delta(key, val):
    cur[key] = val
    if key in prev and isinstance(val, (int, float)):
        d = val - prev[key]
        return f"{val:,} ({'+' if d >= 0 else ''}{d:,} this week)"
    return f"{val:,}"

# YouTube
try:
    yt = build("youtube", "v3", credentials=cred(E["REFRESH_TOKEN"]))
    ch = yt.channels().list(part="statistics,contentDetails,snippet", mine=True).execute()["items"][0]
    s = ch["statistics"]
    lines += ["### YouTube", f"- Channel: {ch['snippet']['title']}",
              f"- Subscribers: {delta('yt_subs', int(s.get('subscriberCount', 0)))}",
              f"- Total views: {delta('yt_views', int(s.get('viewCount', 0)))}",
              f"- Videos: {delta('yt_videos', int(s.get('videoCount', 0)))}"]
    uploads = ch["contentDetails"]["relatedPlaylists"]["uploads"]
    items = yt.playlistItems().list(part="contentDetails", playlistId=uploads, maxResults=50).execute().get("items", [])
    ids = [i["contentDetails"]["videoId"] for i in items]
    vids = yt.videos().list(part="snippet,statistics", id=",".join(ids)).execute().get("items", []) if ids else []
    recent = [v for v in vids if v["snippet"]["publishedAt"] >= week_ago.isoformat() + "Z"]
    lines.append(f"- Uploaded this week: {len(recent)}")
    top = sorted(vids, key=lambda v: int(v["statistics"].get("viewCount", 0)), reverse=True)[:5]
    if top:
        lines.append("- Top videos (latest 50):")
        lines += [f"  - {v['snippet']['title'][:70]}: {int(v['statistics'].get('viewCount', 0)):,} views" for v in top]
    lines.append("")
except Exception as e:
    problems.append(f"YouTube stats fail: {str(e)[:150]}")

# Blog + Search Console
try:
    bc = cred(E["BLOGGER_REFRESH_TOKEN"])
    blogger = build("blogger", "v3", credentials=bc)
    total, week = 0, 0
    req = blogger.posts().list(blogId=E["BLOG_ID"], maxResults=500, fetchBodies=False, status="LIVE")
    while req is not None:
        res = req.execute()
        for p in res.get("items", []):
            total += 1
            if p.get("published", "") >= week_ago.strftime("%Y-%m-%d"):
                week += 1
        req = blogger.posts().list_next(req, res)
    lines += ["### Blog (Paisa Smart)", f"- Total posts: {delta('blog_posts', total)}", f"- Published this week: {week}"]
    try:
        pv = blogger.pageViews().get(blogId=E["BLOG_ID"], range="7DAYS").execute()
        views7 = int(next((c["count"] for c in pv.get("counts", []) if c.get("timeRange") == "SEVEN_DAYS"), 0))
        lines.append(f"- Blogger page views (7 days): {views7:,}")
    except Exception as e:
        problems.append(f"Blogger pageviews fail: {str(e)[:120]}")
    sc = build("searchconsole", "v1", credentials=bc)
    end = (now - datetime.timedelta(days=3)).date()
    start = end - datetime.timedelta(days=6)
    r = sc.searchanalytics().query(siteUrl=SITE, body={"startDate": str(start), "endDate": str(end)}).execute()
    row = (r.get("rows") or [{"clicks": 0, "impressions": 0}])[0]
    lines.append(f"- Google Search ({start} to {end}): {int(row['clicks'])} clicks, {int(row['impressions'])} impressions")
    try:
        st = json.load(open("index_state.json"))
        idx = sum(1 for v in st.values() if v.get("verdict") == "PASS")
        lines.append(f"- Indexed pages (last check): {idx} / {len(st)}")
    except Exception:
        pass
    lines.append("")
except Exception as e:
    problems.append(f"Blog stats fail: {str(e)[:150]}")

# Facebook
if E.get("FB_PAGE_TOKEN"):
    try:
        fb = requests.get("https://graph.facebook.com/v21.0/me", timeout=30,
                          params={"fields": "name,followers_count,fan_count", "access_token": E["FB_PAGE_TOKEN"]}).json()
        if "error" in fb:
            raise Exception(fb["error"].get("message"))
        lines += ["### Facebook", f"- Page: {fb.get('name')}",
                  f"- Followers: {delta('fb_followers', int(fb.get('followers_count', 0)))}", ""]
    except Exception as e:
        problems.append(f"Facebook stats fail: {str(e)[:150]}")

# Automation health
gh, repo = E.get("GITHUB_TOKEN"), E.get("GITHUB_REPOSITORY")
if gh and repo:
    try:
        h = {"Authorization": f"Bearer {gh}", "Accept": "application/vnd.github+json"}
        runs = requests.get(f"https://api.github.com/repos/{repo}/actions/runs", headers=h, timeout=30,
                            params={"created": ">=" + week_ago.strftime("%Y-%m-%d"), "per_page": 100}).json().get("workflow_runs", [])
        stat = collections.defaultdict(lambda: collections.Counter())
        for r in runs:
            stat[r["name"]][r.get("conclusion") or r.get("status")] += 1
        lines.append("### Automations (last 7 days)")
        for name, c in sorted(stat.items()):
            bad = c.get("failure", 0) + c.get("timed_out", 0)
            mark = "OK" if bad == 0 else f"{bad} FAILED"
            lines.append(f"- {name}: {c.get('success', 0)} successful, {mark}")
            if bad:
                problems.append(f"{name} failed {bad} time(s), check the Actions tab")
        lines.append("")
    except Exception as e:
        problems.append(f"GitHub runs fail: {str(e)[:120]}")

if problems:
    lines += ["### Needs attention"] + [f"- {p}" for p in problems]

report = f"## Weekly growth report ({now.date()})\n\n" + "\n".join(lines)
print(report)
json.dump({**prev, **cur, "date": str(now.date())}, open("growth_state.json", "w"), indent=1)
if gh and repo:
    requests.post(f"https://api.github.com/repos/{repo}/issues", timeout=30,
                  headers={"Authorization": f"Bearer {gh}", "Accept": "application/vnd.github+json"},
                  json={"title": f"Weekly growth report {now.date()}", "body": report})

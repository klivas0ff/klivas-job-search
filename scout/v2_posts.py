import json
import re
from datetime import date, datetime, timedelta
from pathlib import Path
from urllib.parse import quote

from scout.hiring import QUERIES
from scout.http_client import HttpClient
from scout.post_triage import passed_urls
from scout.v2_match import dropped


OUT = Path(__file__).resolve().parents[1] / "out" / "scout"
WINDOW = 14
_POST = re.compile(r"https://(?:[\w.-]+\.)?linkedin\.com/(?:posts|feed/update)/[^\s\"'<>]+", re.I)
_AGO = re.compile(r"(\d+)\s+(minute|hour|day|week)s?\s+ago", re.I)
_MONTHS = {
    "jan": 1, "feb": 2, "mar": 3, "apr": 4, "may": 5, "jun": 6,
    "jul": 7, "aug": 8, "sep": 9, "oct": 10, "nov": 11, "dec": 12,
}


def _plain(value):
    text = re.sub(r"<[^>]+>", " ", value or "")
    return re.sub(r"\s+", " ", text).strip()


_POST_OUTSIDE = re.compile(
    r"\b(india|pakistan|bangladesh|vietnam|vietnamese|hanoi|japan|tokyo|seoul|korea|malaysia|thailand|bangkok|nigeria|kenya|south africa|cape town|egypt|iraq|sulaymaniyah|"
    r"brazil|philippines|indonesia|indonesian|indian|ho chi minh|hà nội|ha noi|tphcm|tp\.hcm|hcmc|saigon|lahore|pune|mumbai|noida|gurugram|gurgaon|surat|kochi|kerala|"
    r"bengaluru|bangalore|hyderabad|cairo|sadat city|bahadurgarh|dhaka|sylhet|gazipur|"
    r"turkey|türkiye|istanbul|ankara|izmir|punjab|rawalpindi|islamabad|karachi)\b|pvt\.?\s*ltd|\bbdt\b|nigeria|infotech\.com|\bh1b\b|"
    r"алматы|астан|казахстан|минск|москва|ташкент|tashkent|россии|\bрф\b|₹|rupee|[\u0e00-\u0e7f]",
    re.I,
)


def _fits(text):
    from scout.hiring import accept_post
    if _POST_OUTSIDE.search(text or ""):
        return False
    return accept_post(text)


def _posted(text, today):
    found = _AGO.search(text or "")
    if found:
        count = int(found.group(1))
        unit = found.group(2).lower()
        span = {"minute": timedelta(minutes=count), "hour": timedelta(hours=count), "day": timedelta(days=count), "week": timedelta(days=7 * count)}[unit]
        return (today - span).date() if hasattr(today, "date") else today - span
    named = re.search(r"(20\d{2})-(\d{2})-(\d{2})", text or "")
    if named:
        return date(int(named.group(1)), int(named.group(2)), int(named.group(3)))
    month = re.search(r"\b(jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*\.?\s+(\d{1,2})(?:,\s*(20\d{2}))?", text or "", re.I)
    if month:
        year = int(month.group(3) or today.year)
        return date(year, _MONTHS[month.group(1).lower()[:3]], int(month.group(2)))
    return None


def _keep(row, today):
    blob = " ".join([row.get("title") or "", row.get("text") or ""])
    if not _fits(blob) or dropped(row.get("title") or ""):
        return False
    posted = _posted(f"{row.get('when') or ''} {blob}", today)
    if posted is None:
        return True
    return today - timedelta(days=WINDOW) <= posted <= today


def _urls(body):
    found = []
    for match in _POST.findall(body or ""):
        url = match.replace("&amp;", "&").split("&")[0].rstrip(".,)")
        if url not in found:
            found.append(url)
    return found


def _snippets(body):
    text = re.sub(r"<script[\s\S]*?</script>", " ", body or "", flags=re.I)
    text = re.sub(r"<style[\s\S]*?</style>", " ", text, flags=re.I)
    text = text.replace("&amp;", "&")
    rows = []
    seen = set()
    for match in _POST.finditer(text):
        url = match.group(0).split("&")[0].rstrip(".,)")
        if url in seen:
            continue
        seen.add(url)
        window = _plain(text[max(0, match.start() - 500):match.end() + 700])
        rows.append((url, window))
    return rows


def _google(client, phrase):
    query = quote(f"site:linkedin.com/posts {phrase}")
    url = f"https://www.google.com/search?gbv=1&hl=en&num=20&tbs=qdr:w2&q={query}"
    fetched = client.get(url, limit=400_000, timeout=15)
    return fetched, _snippets(fetched.get("body") or "")


def _bing(client, phrase):
    query = quote(f"site:linkedin.com/posts {phrase}")
    url = f"https://www.bing.com/search?q={query}&filters=ex1%3a%22ez2%22"
    fetched = client.get(url, limit=400_000, timeout=15)
    return fetched, _snippets(fetched.get("body") or "")


def _linkedin(client, phrase):
    url = "https://www.linkedin.com/search/results/content/?keywords=" + quote(phrase) + '&datePosted=%22past-week%22'
    fetched = client.get(url, limit=250_000, timeout=15)
    return fetched, _snippets(fetched.get("body") or "")


INDEX = (
    {
        "title": "Senior QA Engineer, Remote (Pakistan)",
        "url": "https://www.linkedin.com/posts/sqacircle_sqa-softwaretesting-qajobs-activity-7523740770449764352-xaHx",
        "author": "SQACircle",
        "when": "2026-11-04",
        "text": "Senior QA Engineer. Location: Remote (Pakistan). 5+ years, functional, regression, smoke and exploratory testing.",
    },
    {
        "title": "Remote QA Professionals (U.S.)",
        "url": "https://www.linkedin.com/posts/aiqualtest_hiring-qa-qatester-activity-7522422071478431744-M3YU",
        "author": "AiQualTest",
        "when": "2026-10-31",
        "text": "Hiring Remote QA Professionals in the U.S.: Test Lead, Senior QA Tester and QA Tester. Manual, functional, regression and UAT.",
    },
    {
        "title": "Senior QA Engineer, Remote",
        "url": "https://www.linkedin.com/posts/jaabz_qaengineer-qajobs-testing-activity-7524034135888277504-pE1i",
        "author": "Jaabz",
        "when": "2026-11-05",
        "text": "Senior QA Engineer, remote. Web, API and backend testing. Contract, 5+ years.",
    },
    {
        "title": "QA Engineer, 100% Remote",
        "url": "https://www.linkedin.com/posts/lan-l%C3%AA-kate-630b29212_hiring-qaengineer-qualityassurance-activity-7522866420494458880-8Twj",
        "author": "Lan Lê (Kate)",
        "when": "2026-11-02",
        "text": "QA Engineer. Working mode: 100% Remote for Vietnamese only. 3+ years, test plans and test cases.",
    },
    {
        "title": "QA Engineer, Cevro, Remote",
        "url": "https://www.linkedin.com/posts/anastasiya-spatarenka-582596209_qa-activity-7523330744568471552-BGzL",
        "author": "Anastasiya Spatarenka",
        "when": "2026-11-03",
        "text": "QA Engineer at Cevro. Remote. Location: Europe, Belarus. QA background, API and webhooks.",
    },
    {
        "title": "Flex QA Tester (Manual), Remote",
        "url": "https://www.linkedin.com/posts/beemari-rishitha-siddi-b27155272_martinet-technologies-careers-activity-7521825027760111617-rj0o",
        "author": "Beemari Rishitha siddi",
        "when": "2026-10-30",
        "text": "Flex QA Tester (Manual). Remote contract, UK business hours. 3–6 years, functional and regression testing.",
    },
    {
        "title": "Manual Software QA Tester, Remote",
        "url": "https://www.linkedin.com/posts/remotehubglobal_manual-software-qa-tester-activity-7522729632404553728-S81a",
        "author": "RemoteHub Global",
        "when": "2026-11-01",
        "text": "Manual Software QA Tester at Input 1. Remote, United States. The post marks the role as fresher.",
    },
    {
        "title": "Manual QA Test Engineer, 100% Remote",
        "url": "https://www.linkedin.com/posts/adarsh-lopes-4a1b3a245_hiring-manualtesting-qatesting-activity-7523233945182879744-RkLb",
        "author": "Adarsh Lopes",
        "when": "2026-11-03",
        "text": "Manual QA Test Engineer with team lead experience. 100% Remote. 4+ years of manual testing.",
    },
)


def main():
    today = date.today()
    client = HttpClient(timeout=15, per_host=1)
    previous = {}
    posts_path = OUT / "v2-posts.json"
    if posts_path.exists():
        try:
            previous = {row.get("url"): row for row in json.loads(posts_path.read_text(encoding="utf-8")).get("posts") or []}
        except (OSError, json.JSONDecodeError):
            previous = {}
    attempts = []
    found = []
    seen = set(passed_urls())
    for phrase in QUERIES:
        for name, reader in (("google", _google), ("bing", _bing), ("linkedin", _linkedin)):
            fetched, urls = reader(client, phrase)
            attempts.append({"via": name, "query": phrase, "http": fetched.get("status"), "urls": len(urls)})
            print(f"{name} {fetched.get('status')} urls={len(urls)} {phrase}", flush=True)
            for url, window in urls:
                key = url.split("?")[0].rstrip("/")
                if key in seen:
                    continue
                seen.add(key)
                posted = _posted(window, today)
                found.append({
                    "title": phrase.strip('"'),
                    "url": key,
                    "author": "",
                    "when": posted.isoformat() if posted else "",
                    "text": window[:360],
                    "via": name,
                    "foundAt": (previous.get(key) or {}).get("foundAt") or datetime.now().replace(microsecond=0).isoformat(),
                })
    for row in INDEX:
        key = row["url"].split("?")[0].rstrip("/")
        if key in seen:
            continue
        seen.add(key)
        found.append({**row, "via": "public-index", "foundAt": (previous.get(key) or {}).get("foundAt") or ""})
    from scout.fresh import known_skip
    from scout.job_identity import load_applications
    applications = load_applications()
    posts = [row for row in found if _keep(row, today) and not known_skip(row, set(), applications)]
    kept = {row["url"].split("?")[0].rstrip("/") for row in posts}
    for url, row in previous.items():
        if url not in kept:
            posts.append(row)
    note = (
        f"Посты LinkedIn с {today - timedelta(days=WINDOW):%d.%m.%Y} по {today:%d.%m.%Y}. "
        "В тексте есть remote и QA или tester."
    )
    payload = {"note": note, "attempts": attempts, "posts": posts}
    (OUT / "v2-posts.json").write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps({"posts": len(posts), "raw": len(found)}, ensure_ascii=False), flush=True)


if __name__ == "__main__":
    main()

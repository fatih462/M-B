"""Downloads with an on-disk cache (data/cache). Use --refresh to re-download."""
import io
import json
import re
import time
import zipfile

import requests

from . import config as C

REFRESH = False
_session = requests.Session()
_session.headers["User-Agent"] = C.USER_AGENT


def _get(url, *, method="GET", tries=4, **kw):
    for i in range(tries):
        try:
            r = _session.request(method, url, timeout=120, **kw)
            if r.status_code == 404:
                return r
            r.raise_for_status()
            return r
        except requests.RequestException:
            if i == tries - 1:
                raise
            time.sleep(2 ** (i + 1))


def cached(name, url, *, binary=True, method="GET", **kw):
    """Return bytes of `url`, cached under data/cache/name. Returns None on 404."""
    path = C.CACHE / name
    if path.exists() and not REFRESH:
        return path.read_bytes()
    r = _get(url, method=method, **kw)
    if r.status_code == 404:
        return None
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(r.content)
    return r.content


def ams_section(section):
    raw = cached(f"ams3356/{section.replace(' ', '_')}.json",
                 C.AMS_URL.format(section=requests.utils.quote(section)))
    return json.loads(raw)


def bls():
    payload = {"seriesid": list(C.BLS_SERIES), "startyear": str(C.BLS_YEARS[0]),
               "endyear": str(C.BLS_YEARS[1])}
    raw = cached("bls/average_prices.json", C.BLS_URL, method="POST", json=payload)
    d = json.loads(raw)
    if d.get("status") != "REQUEST_SUCCEEDED":
        raise RuntimeError(f"BLS API: {d.get('message')}")
    return d


def zipped_text(name, url):
    raw = cached(name, url)
    z = zipfile.ZipFile(io.BytesIO(raw))
    return z.read(z.namelist()[0]).decode("latin-1")


def text(name, url):
    return cached(name, url).decode("latin-1")


def pa_sheet(year, month):
    return cached(f"pa/{year}-{month:02d}.pdf", C.PA_URL.format(y=year, m=month))


def weekly_reports(max_pages=30):
    """All archived weekly retail dairy reports on ESMIS (PDF bytes), plus the current one from AMS.
    ESMIS lists them 10 per page, newest first."""
    links = []
    for page in range(max_pages):
        html = cached(f"weekly/index_{page}.html", C.WEEKLY_INDEX_URL.format(page=page)).decode("utf8", "ignore")
        found = re.findall(r'href="(/sites/default/release-files/[^"]+?\.PDF)"', html, flags=re.I)
        new = [u for u in found if u not in links]
        if not new:
            break
        links += new
        dates = re.findall(r"national-retail-report/(\d{4}-\d{2}-\d{2})", html)
        if dates and max(dates) < C.WEEKLY_START:
            break
    out = []
    for u in links:
        name = "weekly/" + "_".join(u.split("/")[-3:-1]) + ".pdf"
        b = cached(name, C.WEEKLY_BASE + u)
        if b and b[:4] == b"%PDF":
            out.append((C.WEEKLY_BASE + u, b))
    cur = cached("weekly/current_dybretail.pdf", C.WEEKLY_CURRENT_URL)
    if cur and cur[:4] == b"%PDF":
        out.append((C.WEEKLY_CURRENT_URL, cur))
    return out

import random, time
import requests
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry
from config.settings import USER_AGENTS, REQUEST_TIMEOUT, HTTP_PROXY, HTTPS_PROXY, ALL_PROXY

def _session():
    s = requests.Session()
    retries = Retry(
        total=5,
        backoff_factor=0.5,
        status_forcelist=(429, 500, 502, 503, 504),
        allowed_methods=False  # tüm yöntemlerde retry
    )
    s.mount("http://",  HTTPAdapter(max_retries=retries))
    s.mount("https://", HTTPAdapter(max_retries=retries))
    proxies = {}
    if ALL_PROXY:
        proxies = {"http": ALL_PROXY, "https": ALL_PROXY}
    else:
        if HTTP_PROXY:  proxies["http"] = HTTP_PROXY
        if HTTPS_PROXY: proxies["https"] = HTTPS_PROXY
    if proxies:
        s.proxies.update(proxies)
    return s

def fetch_text(url, extra_headers=None, timeout=REQUEST_TIMEOUT):
    headers = {"User-Agent": random.choice(USER_AGENTS)}
    if extra_headers:
        headers.update(extra_headers)
    with _session() as s:
        r = s.get(url, headers=headers, timeout=timeout)
        r.raise_for_status()
        r.encoding = r.apparent_encoding or r.encoding
        return r.text

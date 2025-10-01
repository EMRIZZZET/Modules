from utils.log import info, err
from utils.time import polite_sleep
from core.http import fetch_text
from core.parsing import to_soup, text_or_none
from core.storage import seen, mark, append_jsonl
from config.settings import MIN_DELAY, MAX_DELAY

URLS = [
  "https://httpbin.org/html",
  "https://example.com/",
]

def run():
    for url in URLS:
        info("fetching", url=url)
        try:
            html = fetch_text(url)
            soup = to_soup(html)
            title = text_or_none(soup.find("h1")) or text_or_none(soup.find("title"))
            key = f"{url}|{title}"
            if seen(key):
                info("skip_duplicated", key=key)
            else:
                item = {"url": url, "title": title}
                append_jsonl(item)
                mark(key)
            polite_sleep(MIN_DELAY, MAX_DELAY)
        except Exception as e:
            err("fetch_failed", url=url, error=str(e))

if __name__ == "__main__":
    run()

from bs4 import BeautifulSoup

def to_soup(html: str):
    return BeautifulSoup(html, "lxml")

def text_or_none(el):
    return el.get_text(strip=True) if el else None

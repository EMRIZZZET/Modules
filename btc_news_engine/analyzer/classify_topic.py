from __future__ import annotations

TOPIC_RULES = [
    ("etf_regulation", ["sec", "etf", "approval", "futures etf", "spot etf", "regulator", "regulation", "lawsuit", "court"]),
    ("macro_liquidity", ["inflation", "cpi", "interest rate", "fed", "ecb", "liquidity", "qe", "qt", "treasury", "macro"]),
    ("onchain_dev", ["upgrade", "soft fork", "hard fork", "taproot", "ordinals", "lightning", "protocol", "client release", "bip"]),
    ("institutional_adoption", ["blackrock", "fidelity", "adopts", "custody", "microstrategy", "institutional", "etp"]),
    ("security_incident", ["hack", "exploit", "vulnerability", "breach", "scam", "rug pull"]),
    ("exchange_outage", ["outage", "halt", "withdrawal suspended", "deposit suspended", "downtime", "incident"]),
    ("community_sentiment", ["tweet", "x.com", "reddit", "community", "sentiment", "opinion", "influencer", "survey"]),
]

DEFAULT_TOPIC = "community_sentiment"

def classify_topic(title: str, content: str) -> str:
    t = (title or "").lower()
    c = (content or "").lower()
    text = t + " " + c
    for topic, keywords in TOPIC_RULES:
        for k in keywords:
            if k in text:
                return topic
    return DEFAULT_TOPIC

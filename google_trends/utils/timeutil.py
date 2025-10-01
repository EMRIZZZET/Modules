"""
"3h", "30m", "1h30m", "90s" benzeri süre string'lerini saniyeye çevirir.
Loop modunda bekleme süresini hesaplamak için kullanıyoruz.
"""
def parse_interval(s: str) -> int:
    total, n = 0, ""
    for ch in s.strip():
        if ch.isdigit():
            n += ch
        else:
            v = int(n or 0)
            if ch == "h": total += v * 3600
            elif ch == "m": total += v * 60
            elif ch == "s": total += v
            n = ""
    return max(total, 60)  # minimum 60 sn

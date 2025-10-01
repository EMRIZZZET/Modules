"""
confik/settings.py
sistem genelinde kullanılar ayarlar ve sabitler.
-sadece trends24 kaynağını kullanıyoruz(tek kaynak)
-llm sınıflandırma openai ile , cache yok ; batch halinde çalışır.
-skor ve delta pencereleri burada yönetilir.
"""

import os
from datetime import timedelta

#-----------------------
# Kaynak yapılandırması
#-----------------------
# Trends24 ana adresi
TRENDS24_BASE = "https://trends24.in"

#hangi lokasyonlardan trend çekilecek?
# "ww" dünya geneli (root sayfa), geri kalanlar ülke slug ı
#ihtiyaca göre listeyi genişletebilirsin

REGIONS = [
    "",  # Global (root)
    "united-states",
    "united-kingdom",
    "canada",
    "germany",
    "france",
    "italy",
    "spain",
    "netherlands",
    "japan",
    "south-korea",
    "turkey",
    "india",
    "indonesia",
    "brazil",
    "argentina",
    "mexico",
    "nigeria",
    "australia",
    "philippines",
    "south-africa",
    "russia",
    "uae",
    "china",
]

#-----------------------------
#ağırlıklandırma parametreleri
#-----------------------------

# rabk ağırlığı: w_rank = 1 / (rank** RANK_ALPHA)
# alpha yükseldikçe üst sıralar daha baskın olur
RANK_ALPHA = 0.6


#------------------
# LLM parametreleri
#------------------
#Ortam değişkenleri ile ovveride edilebilir
OPENAI_MODEL = os.getenv("OPENAI_MODEL","gpt-4o-mini")
LLM_TEMP = float(os.getenv("LLM_TEMP", "0.0"))
LLM_MAX_TOKENS = int(os.getenv("LLM_MAX_TOKENS","800"))
LLM_BATCH_SIZE = int(os.getenv("LLM_BATCH_SIZE","80"))

#---------------------
#Delta pencereleri
#---------------------
#trend_score tarihçesi için kıyas pencereleri
DELTA_24H = timedelta(hours=24)
DELTA_7D = timedelta(days=7)

#------------------------
#Yol / çıktı isimleri (main.py doldurur)
# -----------------------
#bu dosyada sabit tutmuyoruz; main.py runtime da timestamp ile yolları oluşturacak
#örn:
# data/raw/trends_{stamp}.json
# data/processed/merged_{stamp}.json
# data/processed/llm_labels_{stamp}.json
# reports/trend_score.json
# reports/trend_score_history.json










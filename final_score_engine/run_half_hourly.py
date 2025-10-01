import os
import time
from datetime import datetime
from report_generator import save_report
from score_logger import append_log

def run_module(path, command):
    print(f"\n🚀 Modül Çalıştırılıyor: {path} > {command}")
    os.system(f"cd {path} && {command}")

def main_loop():
    while True:
        now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        print(f"\n⏰ [{now}] Yeni döngü başladı")

        # 📦 Saatlik çalışan modüller
        run_module("../btc_tweets", "python3 final_skor.py")
        run_module("../google_trends", "python3 main.py --once")
        run_module("../crypto_sentiment_engine", "python3 runner/job_runner.py")
        run_module("../trends_module", "python3 main.py")

        # 📊 Final skor üret ve raporla
        result = save_report()
        append_log(result)

        print("😴 30 dakika uykuya geçiliyor...\n")
        time.sleep(1800)

if __name__ == "__main__":
    main_loop()

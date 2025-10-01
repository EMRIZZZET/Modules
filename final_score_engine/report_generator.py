import json
from datetime import datetime
from pathlib import Path
from engine import calculate_final_score

# logs klasörünü oluştur
Path("logs").mkdir(parents=True, exist_ok=True)

def save_report():
    result = calculate_final_score()
    timestamp = datetime.utcnow().strftime("%Y%m%d_%H%M%S")

    json_path = Path("logs") / f"final_score_report_{timestamp}.json"
    md_path = Path("logs") / f"final_score_report_{timestamp}.md"

    # JSON rapor
    with open(json_path, "w", encoding="utf-8") as f:
        json.dump(result, f, indent=2, ensure_ascii=False)

    # Markdown rapor
    with open(md_path, "w", encoding="utf-8") as f:
        f.write(f"# Final Skor Raporu ({timestamp})\n\n")
        f.write(f"**Final Skor:** {result['final_score']} / 100\n\n")
        f.write("## Modüller:\n")
        for comp in result.get("components", []):
            f.write(f"- {comp['name']}: {comp['score']} (w={comp['weight']})\n")

    return result

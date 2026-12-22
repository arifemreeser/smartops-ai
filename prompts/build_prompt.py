"""SmartOps prompt kütüphanesi: parçaları birleştirip prompt stratejileri üretir.

Birleşmiş promptu görmek için repo kök klasöründen:
    python3 -m prompts.build_prompt v5_few_shot
"""
import sys
from pathlib import Path

PROMPTS = Path(__file__).resolve().parent
ROOT = PROMPTS.parent

# Her strateji hangi parçalardan oluşur? None: Arif'in kök klasördeki prompt.txt dosyası.
STRATEGIES = {
    "baseline": None,
    # v5: v4 + agent'ın yeni yeteneği (risk sorusunda stok miktarı verilmezse envanterdeki stok
    # kullanılır), golden setteki bulgular (sipariş vermem gereken = öneri; 30 gün sorusunda "stok" şart değil)
    # ve biçim düzeltmesi (rules_v4): v4'teki "argümanı boş bırak: {}" cümlesiyle Qwen çağrıyı düz metne
    # yazıyordu (22.12.2026 canlı ölçüm).
    "v5_zero_shot": ["system_v4.md", "rules_v4.md", "tools_v5.md"],
    "v5_few_shot": ["system_v4.md", "rules_v4.md", "tools_v5.md", "examples_v5.md"],
    # Önceki sürüm: v4, sekiz araçlı agent için (v3 + stockout_30d, recommend_orders, inventory_forecast).
    # evaluate_stock_risk için stok miktarını şart koşar; ilk canlı ölçüm (21.12.2026) bununla yapıldı.
    "v4_zero_shot": ["system_v4.md", "rules_v3.md", "tools_v4.md"],
    "v4_few_shot": ["system_v4.md", "rules_v3.md", "tools_v4.md", "examples_v4.md"],
    # Emekli: v3 beş araçlı agent için yazıldı; yeni üç aracı tanımaz.
    "v3_zero_shot": ["system_v3.md", "rules_v3.md", "tools_v3.md"],
    "v3_few_shot": ["system_v3.md", "rules_v3.md", "tools_v3.md", "examples_v3.md"],
    # Emekli: v1 ve v2 tek araçlı agent için yazıldı. Satış ve tahmin sorularında "araç çağırma"
    # dedikleri için beş araçlı agent'la uyumsuzlar; yalnızca karşılaştırma kaydı olarak duruyorlar.
    "zero_shot": ["system.md", "rules.md", "tools.md"],
    "few_shot": ["system.md", "rules.md", "tools.md", "examples.md"],
    "v2": ["system.md", "rules_v2.md", "tools_v2.md", "examples_v2.md"],
}
# Bugünkü agent'la ölçülen stratejiler (run_eval --mode live varsayılanı).
CURRENT = ["baseline", "v5_zero_shot", "v5_few_shot"]
DEFAULT = "v5_few_shot"


def build_prompt(strategy=DEFAULT):
    """Seçilen stratejinin system prompt metnini döndürür."""
    if strategy not in STRATEGIES:
        raise ValueError(f"Bilinmeyen strateji: {strategy}. Seçenekler: {', '.join(STRATEGIES)}")
    parts = STRATEGIES[strategy]
    if parts is None:  # agent.py'nin gönderdiği metnin birebir aynısı
        return (ROOT / "prompt.txt").read_text(encoding="utf-8")
    return "\n\n".join((PROMPTS / name).read_text(encoding="utf-8").strip() for name in parts)


if __name__ == "__main__":
    print(build_prompt(sys.argv[1] if len(sys.argv) > 1 else DEFAULT))

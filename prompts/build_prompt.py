"""SmartOps prompt kütüphanesi: parçaları birleştirip üç prompt stratejisi üretir.

Birleşmiş promptu görmek için repo kök klasöründen:
    python3 -m prompts.build_prompt few_shot
"""
import sys
from pathlib import Path

PROMPTS = Path(__file__).resolve().parent
ROOT = PROMPTS.parent

# Her strateji hangi parçalardan oluşur? None: Arif'in kök klasördeki prompt.txt dosyası.
STRATEGIES = {
    "baseline": None,
    "zero_shot": ["system.md", "rules.md", "tools.md"],
    "few_shot": ["system.md", "rules.md", "tools.md", "examples.md"],
    # v2: aşırı temkin kuralı kaldırıldı; işlem / gelecek / tek ürün için karar adımları eklendi.
    "v2": ["system.md", "rules_v2.md", "tools_v2.md", "examples_v2.md"],
}


def build_prompt(strategy="v2"):
    """Seçilen stratejinin system prompt metnini döndürür."""
    if strategy not in STRATEGIES:
        raise ValueError(f"Bilinmeyen strateji: {strategy}. Seçenekler: {', '.join(STRATEGIES)}")
    parts = STRATEGIES[strategy]
    if parts is None:  # agent.py'nin gönderdiği metnin birebir aynısı
        return (ROOT / "prompt.txt").read_text(encoding="utf-8")
    return "\n\n".join((PROMPTS / name).read_text(encoding="utf-8").strip() for name in parts)


if __name__ == "__main__":
    print(build_prompt(sys.argv[1] if len(sys.argv) > 1 else "v2"))

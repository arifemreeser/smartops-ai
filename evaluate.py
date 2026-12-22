"""Compare prompts on allowed questions. Reject fallback as a model success."""

from agent import (
    build_graph,
    ROOT,
    TOOL,
    SALES,
    FORECAST,
    RISK,
    BATCH,
    OUT,
    ORDER,
    REPORT,
)
import csv

CASES = [
    ("Kritik stoklar hangileri?", TOOL),
    ("Stoğu düşük ürünler?", TOOL),
    ("Hangi ürünlerin stoğu kritik?", TOOL),
    ("En çok satılan 5 ürün hangisi?", SALES),
    ("3393525 kaç adet satıldı?", SALES),
    ("En çok satan 3 ürün", SALES),
    ("3393525 talep tahmini", FORECAST),
    ("3333332 gelecek ay talep tahmini nedir?", FORECAST),
    ("3458890 için talep tahmini", FORECAST),
    ("3393525 stok 1000 risk nedir?", RISK),
    ("3333332 15000 adet stok yeterli mi?", RISK),
    ("3458890 stok 3000 risk?", RISK),
    ("3393525:1000, 3333332:15000", BATCH),
    ("Toplu rapor 3393525:300, 3458890:50", BATCH),
    ("Önümüzdeki 30 günde hangi ürünlerin stokları tükenebilir?", OUT),
    ("30 günlük stok riski nedir?", OUT),
    ("Hangi ürünler için yeniden sipariş vermeliyim?", ORDER),
    ("Sipariş önerileri nelerdir?", ORDER),
    ("Envanter tahmini", REPORT),
    ("Tüm ürünler için talep tahmini", REPORT),
]
if __name__ == "__main__":
    outputs = []
    for name, path in [
        ("zero", ROOT / "evaluation/zero.txt"),
        ("few", ROOT / "prompt.txt"),
    ]:
        graph = build_graph(prompt_path=path)
        results = []
        for q, expected in CASES:
            state = graph.invoke({"question": q})
            if state.get("fallback"):
                raise RuntimeError("Model erişilemedi. Karşılaştırma durduruldu.")
            actual = state["result"]["tool"]
            results.append(actual or "rejected")
            print(name, q, expected, actual, flush=True)
        outputs.append(results)
    with open(ROOT / "evaluation/results.tsv", "w", encoding="utf-8", newline="") as f:
        w = csv.writer(f, delimiter="\t", lineterminator="\n")
        w.writerow(["question", "expected", "zero", "few"])
        for (q, expected), zero, few in zip(CASES, *outputs):
            w.writerow([q, expected, zero, few])

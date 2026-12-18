"""SmartOps terminal sohbeti. Her soru bağımsız değerlendirilir."""
import sys
from agent import TOOL, build_graph, chat, check_stock_risk


def run(ask):
    expected = check_stock_risk()
    for question, tool in [("Hangi ürünlerin stoğu kritik?", TOOL),
                           ("En çok satılan 5 ürün hangisi?", None)]:
        print(question, flush=True)
        result = ask(question)
        print("Araç:", result["tool"] or "yok")
        print(result["answer"])
        if result["tool"] != tool or result["data"] != (expected if tool else []):
            raise RuntimeError(f"Kontrol başarısız. Beklenen araç = {tool}, sonuç = {result}")
    print("İki kontrol de geçti. Kendi sorunu yazabilir veya çıkmak için Enter'a basabilirsin.")
    while True:
        try:
            question = input("Sen > ").strip()
        except EOFError:
            return
        if not question or question.lower() in {"exit", "çıkış"}:
            return
        result = ask(question)
        print("Araç:", result["tool"] or "yok")
        print(result["answer"])


if __name__ == "__main__":
    if "--demo" in sys.argv:
        print("Kurallı demo • Yapay zekâ kapalı")
        run(lambda question: chat(question, demo=True))
    else:
        print("Canlı model • LangGraph ve Ollama")
        graph = build_graph()
        run(lambda question: graph.invoke({"question": question})["result"])

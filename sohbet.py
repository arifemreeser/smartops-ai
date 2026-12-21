"""SmartOps terminal sohbeti. Her soru bağımsız değerlendirilir."""
import os
import sys
from agent import build_graph, chat


def run(ask):
    print("Örnekler • Kritik stoklar? | En çok satılan 5 ürün hangisi?")
    print("3393525 talep tahmini | 3393525 stok 1000 risk nedir? | 3393525:1000, 3333332:20000")
    print("Çıkmak için Enter'a bas.")
    while True:
        try:
            question = input("Sen > ").strip()
        except EOFError:
            return
        if not question or question.lower() in {"exit", "çıkış"}:
            return
        try:
            result = ask(question)
        except (ValueError, OSError) as exc:
            print("Veri hatası —", exc)
            continue
        print("Araç:", result["tool"] or "yok")
        print(result["answer"])


if __name__ == "__main__":
    if "--demo" in sys.argv:
        print("Kurallı demo • Yapay zekâ kapalı")
        run(lambda question: chat(question, demo=True))
    else:
        print("LangGraph • Qwen CPU" if os.getenv("SMARTOPS_GGUF") else "LangGraph • Ollama")
        graph = build_graph()
        run(lambda question: graph.invoke({"question": question})["result"])

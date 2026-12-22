from pathlib import Path
from streamlit.testing.v1 import AppTest

at = AppTest.from_file(
    str(Path(__file__).resolve().parents[1] / "frontend/app.py"), default_timeout=150
).run()
print("start", at.exception, at.error)
at.radio(key="page_tr").set_value("Talep Tahmini").run()
print("forecast", at.exception, at.error, [r.value for r in at.metric])
assert [r.value for r in at.metric] == ["250", "57", "88"]
at.radio(key="page_tr").set_value("AI Assistant").run()
for q, expected in [
    ("En çok satılan 5 ürün hangisi?", "analyze_sales"),
    ("Önümüzdeki 30 günde hangi ürünlerin stokları tükenebilir?", "stockout_30d"),
    ("Hangi ürünler için yeniden sipariş vermeliyim?", "recommend_orders"),
]:
    at.chat_input[0].set_value(q).run()
    reply = at.session_state["chat_history"]["__sample__"][-1]
    print(reply.get("tool"), reply["text"][:120])
    assert reply.get("tool") == expected and "Kurallı" not in reply["text"]
    assert not at.exception

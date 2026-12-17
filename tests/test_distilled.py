from src.cegis import check_reply, Reply
from src.distilled import distilled, chain
from src.protocols.decentralized_lock import DecentralizedLock


def test_distilled_epoch():
    p = DecentralizedLock()
    cti = check_reply(p, Reply("[]")).result.cti
    raw = cti.format_readable()
    text = distilled(p, cti)
    assert text == distilled(p, cti) and raw == cti.format_readable()
    assert "Order (le, reflexive):" in text and " < " in text and "le(Epoch" not in text
    assert "Delta: +held(" in text and "Post-state" not in text
    assert "Witness: N1=Node" in text and "N2=Node" in text
    assert text.count(")=True") >= 3 and "== Node" in text and "=False)=False" in text
    assert "Relevant:" in text and "Background:" in text


def test_partial_order_and_initial():
    assert chain(["a","b"], [("a","a"), ("b","b")]) is None
    p = DecentralizedLock()
    cti = check_reply(p, Reply('["forall N:Node. held(N) => false"]')).result.cti
    text = distilled(p, cti)
    assert "Initial formula:" in text and "Delta:" not in text and "=False" in text

"""
Test dei formati numerici italiani (numeri INVENTATI).

Esecuzione (da dentro app\\):  .venv\\Scripts\\python.exe test_formato.py
"""
from __future__ import annotations

import formato as fmt


def test_formato():
    assert fmt.eur_compatto(123456789.0) == "123 M€" and fmt.eur_compatto(12345678.9) == "12,3 M€"
    assert fmt.eur_compatto(1234567.0) == "1,23 M€" and fmt.eur_compatto(456789.0) == "457 k€"
    assert fmt.eur_compatto(-0.2) == "0 €", "mai -0"
    assert fmt.numero(-0.0001) == "0" and fmt.numero(1234567.891, 2) == "1.234.567,89"
    assert fmt.pct(0.194) == "19,4%" and fmt.pct(None) == "n.d." and fmt.pct(float("nan")) == "n.d."
    assert fmt.formatta_delta(1.2e6, 0.058, "€") == "+1,20 M€ · +5,8%"
    assert fmt.formatta_delta(-0.021, None, "%") == "-2,1 pp"
    assert fmt.formatta(None, "€") == ("n.d.", "")
    assert fmt.formatta_hero(12345678.9, "€") == ("12,3", "M€")
    assert fmt.formatta_hero(456789.0, "€") == ("457", "k€") and fmt.formatta_hero(0.386, "%") == ("38,6", "%")
    assert fmt.segno(0.004, fmt.numero(0.4, 1)) == "+0,4" and fmt.segno(0.0, fmt.numero(0.0, 1)) == "0,0"
    assert fmt.mese_label(2027, 3) == "mar 27" and fmt.periodo_label(2027, 1, 12) == "anno 2027"
    print("OK - formati italiani (M€/k€, %, pp, n.d., mai -0)")


if __name__ == "__main__":
    test_formato()

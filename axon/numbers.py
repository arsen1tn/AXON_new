"""Turns a dictated sum such as "1,3 млн 161 минус 121,100" into calculator keys."""
import re
from decimal import Decimal

SIGNS = (("умножить на", "*"), ("помножить на", "*"), ("разделить на", "/"), ("поделить на", "/"),
         ("минус", "-"), ("плюс", "+"), ("×", "*"), ("÷", "/"), ("−", "-"), ("–", "-"))
MULT = {"тыс": 10**3, "млн": 10**6, "милли": 10**6, "млрд": 10**9, "миллиард": 10**9}
PART = re.compile(r"\s*(\d+(?:[.,]\d+)?)\s*(?:(миллиард|милли|млрд|млн|тыс)[а-я]*\.?)?\s*")

# 1-3 digits, a separator, then whole groups of three: a large number, not a fraction
GROUPED = re.compile(r"(?<![\d.,])[1-9]\d{0,2}(?:[.,](?:\d{3})+)+(?![\d]|[.,]\d|\s*(?:тыс|мил|млн|млрд))")

def operand(text):
    total, position = Decimal(0), 0
    while position < len(text):
        m = PART.match(text, position)
        if not m:
            return None
        total += Decimal(m[1].replace(",", ".")) * MULT.get(m[2], 1)
        position = m.end()
    return total if position else None

def expression(text):
    """Returns keys like "1300161-121100", or None if this is not a sum."""
    text = text.lower()
    for word, sign in SIGNS:
        text = text.replace(word, sign)
    text = text.strip(" .=?!")
    text = re.sub(r"(?<=\d)[ \u00a0](?=\d{3}(?!\d))", "", text)          # 121 100
    text = GROUPED.sub(lambda m: re.sub(r"[.,]", "", m[0]), text)  # 121,100 and 1.321161
    parts = re.split(r"([-+*/])", text)
    if len(parts) < 3:
        return None
    for i in range(0, len(parts), 2):
        value = operand(parts[i].strip(" ()"))
        if value is None:
            return None
        parts[i] = format(value.normalize(), "f").replace(".", ",")
    return "".join(parts)

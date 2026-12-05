import re
from edgar import fetch_text

TITLES = {
    "1": r"Business", "1A": r"Risk\s+Factors", "1B": r"Unresolved\s+Staff",
    "1C": r"Cybersecurity", "2": r"Properties", "3": r"Legal\s+Proceedings",
    "4": r"Mine\s+Safety", "5": r"Market\s+for", "6": r"(?:\[?Reserved\]?|Selected)",
    "7": r"Management.s\s+Discussion", "7A": r"Quantitative\s+and\s+Qualitative",
    "8": r"Financial\s+Statements", "9": r"Changes\s+in\s+and\s+Disagreements",
    "9A": r"Controls\s+and\s+Procedures", "9B": r"Other\s+Information",
    "9C": r"Disclosure\s+Regarding",
}
KEEP = ["1A", "7", "8"]

def find_heads(text):
    heads = []
    for label, title in TITLES.items():
        pat = re.compile(rf"Item\s+{label}\s*[.:\-–—]?\s*{title}", re.I)
        heads += [(m.start(), label) for m in pat.finditer(text)]
    return sorted(heads)

ORDER = ["1", "1A", "1B", "1C", "2", "3", "4", "5", "6", "7", "7A", "8", "9", "9A", "9B", "9C"]
RANK = {l: i for i, l in enumerate(ORDER)}

def split_items(text):
    heads = find_heads(text)
    best = {}
    for i, (pos, label) in enumerate(heads):
        # a section only ends at a heading for a LATER item; back-references are ignored
        end = next((p for p, l in heads[i + 1:] if RANK[l] > RANK[label]), len(text))
        body = text[pos:end]
        if len(body) > len(best.get(label, "")):
            best[label] = body
    if len(best.get("8", "")) < 5000:
        k = text.rfind("Report of Independent Registered Public Accounting Firm")
        if k != -1:
            best["8"] = text[k:]
    return best

def chunk_filing(ticker, text, size=3000):
    items = split_items(text)
    chunks = []
    for label in KEEP:
        body = items.get(label, "")
        n, start = 0, 0
        while start < len(body):
            end = min(start + size, len(body))
            if end < len(body):
                cut = body.rfind(" ", start, end)
                end = cut if cut > start else end
            chunks.append({"id": f"{ticker}-{label}-{n:02d}", "item": label, "text": body[start:end]})
            n += 1
            start = end
    return chunks

if __name__ == "__main__":
    for t in ["AAPL", "TSLA", "NVDA"]:
        cs = chunk_filing(t, fetch_text(t))
        print(t, [(l, sum(c["item"] == l for c in cs)) for l in KEEP])
import os, re, math, json, time
from datetime import date
from dotenv import load_dotenv
from edgar import fetch_text
from chunk import chunk_filing
from rapidfuzz import fuzz

load_dotenv()
PROVIDER = os.getenv("PROVIDER", "groq")
JUDGE_PROVIDER = os.getenv("JUDGE_PROVIDER", PROVIDER)
DEBATE_MODEL = os.getenv("DEBATE_MODEL", "openai/gpt-oss-120b" if PROVIDER == "groq" else "claude-sonnet-5-5")

BULL_Q = ("revenue growth increased net sales record demand margin expansion new products launch "
          "services profit cash flow strong improved higher gross")
BEAR_Q = ("risk adverse decline decreased competition tariffs regulation litigation supply constraints "
          "costs uncertainty material impact lawsuit pressure lower")

_PICK = {}


def pick_judge_model():
    """Judge model: env override, else the first suitable non-gpt-oss chat model on this account."""
    env = os.getenv("JUDGE_MODEL")
    if env:
        return env
    if JUDGE_PROVIDER == "anthropic":
        return "claude-sonnet-5-5"
    if "m" in _PICK:
        return _PICK["m"]
    pick = DEBATE_MODEL
    try:
        from groq import Groq
        ids = [m.id for m in Groq().models.list().data]
        skip = ("whisper", "guard", "tts", "playai", "orpheus", "embed", "safeguard", "gpt-oss")
        ok = [i for i in ids if not any(s in i for s in skip)]
        for pref in ("llama-3.3", "llama", "qwen", "kimi", "gemma"):
            hit = next((i for i in ok if pref in i), None)
            if hit:
                pick = hit
                break
    except Exception:
        pass
    _PICK["m"] = pick
    return pick


def _call_llm(system, user, role="debate", model=None):
    provider = JUDGE_PROVIDER if role == "judge" else PROVIDER
    model = model or (pick_judge_model() if role == "judge" else DEBATE_MODEL)
    if provider == "anthropic":
        from anthropic import Anthropic
        r = Anthropic().messages.create(
            model=model, max_tokens=2000, temperature=0.2, system=system,
            messages=[{"role": "user", "content": user}])
        return r.content[0].text
    from groq import Groq
    extra = {"reasoning_effort": "low"} if "gpt-oss" in model else {}
    r = Groq().chat.completions.create(
        model=model, temperature=0.2, max_completion_tokens=3000,
        messages=[{"role": "system", "content": system}, {"role": "user", "content": user}],
        response_format={"type": "json_object"}, **extra)
    return r.choices[0].message.content


def call_llm(system, user, role="debate", model=None, tries=4):
    for i in range(tries):
        try:
            out = _call_llm(system, user, role, model)
            if out and out.strip():
                return out
            err = "empty response"
        except Exception as e:
            err = str(e)
            if not any(k in err for k in ("413", "429", "json_validate_failed")):
                raise
        if i == tries - 1:
            raise RuntimeError(f"LLM failed after {tries} tries: {err}")
        wait = 30 if ("413" in err or "429" in err) else 3
        print(f"retrying in {wait}s ({err[:60]})...")
        time.sleep(wait)


def parse_json(s):
    return json.loads(s[s.find("{"): s.rfind("}") + 1])


# ---------- retrieval: keyword scoring (BM25-style) per side ----------
def _tok(s):
    return re.findall(r"[a-z]{3,}", s.lower())


def rank(chunks, query, k):
    docs = [_tok(c["text"]) for c in chunks]
    n = len(docs)
    df = {}
    for d in docs:
        for w in set(d):
            df[w] = df.get(w, 0) + 1
    q = set(_tok(query))

    def score(d):
        if not d:
            return 0.0
        tf = {}
        for w in d:
            if w in q:
                tf[w] = tf.get(w, 0) + 1
        s = sum((c / (c + 1.5)) * math.log(1 + n / df[w]) for w, c in tf.items())
        return s / (len(d) ** 0.25)

    best = sorted(range(n), key=lambda i: -score(docs[i]))[:k]
    return [chunks[i] for i in sorted(best)]


def build_context(chunks, side, mkt=None, k=4):
    picked = rank(chunks, BULL_Q if side == "bull" else BEAR_Q, k)
    if mkt:
        picked.append(mkt)
    return "\n\n".join(f"[{c['id']}]\n{c['text']}" for c in picked)


# ---------- valuation snapshot ----------
def market_chunk(ticker):
    try:
        import yfinance as yf
        tk = yf.Ticker(ticker)
        info = tk.info or {}
        hist = tk.history(period="1y")["Close"].dropna()
        price = info.get("currentPrice") or (float(hist.iloc[-1]) if len(hist) else None)
        if price is None:
            return None
        stats = [["Price", f"${price:,.2f}"]]
        if info.get("marketCap"):
            stats.append(["Market cap", f"${info['marketCap'] / 1e9:,.0f}B"])
        if info.get("trailingPE"):
            stats.append(["Trailing P/E", f"{info['trailingPE']:.1f}"])
        if info.get("forwardPE"):
            stats.append(["Forward P/E", f"{info['forwardPE']:.1f}"])
        lo, hi = info.get("fiftyTwoWeekLow"), info.get("fiftyTwoWeekHigh")
        if lo and hi:
            stats.append(["52-week range", f"${lo:,.2f} to ${hi:,.2f}"])
        if len(hist) > 1:
            stats.append(["1-year change", f"{(hist.iloc[-1] / hist.iloc[0] - 1) * 100:+.1f}%"])
        text = f"MARKET DATA (yfinance, {date.today()}): " + "; ".join(f"{k}: {v}" for k, v in stats) + "."
        return {"id": f"{ticker}-MKT-00", "item": "MKT", "text": text, "stats": stats}
    except Exception:
        return None


# ---------- debate ----------
def argue(side, ticker, context):
    system = (
        f"You are the {side.upper()} analyst in a debate about {ticker}. "
        f"Make the 4 strongest {side} arguments using ONLY the excerpts provided. "
        "If a MARKET DATA excerpt is present you may use it for valuation arguments. "
        "Each claim needs an exact quote (max 25 words) copied verbatim from an excerpt, "
        "character for character, with no trimming or rewording inside the quote, "
        "plus the chunk id it came from. "
        'Return JSON only: {"claims":[{"claim":"...","quote":"...","chunk_id":"..."}]}')
    return parse_json(call_llm(system, context))["claims"]


def norm(s):
    s = s.lower()
    for a, b in {"’": "'", "‘": "'", "“": '"', "”": '"',
                 "\u2011": "-", "\u2010": "-", "\u2013": "-", "\u2014": "-",
                 "\u00a0": " "}.items():
        s = s.replace(a, b)
    return " ".join(s.split())


def verify(claims, chunks):
    by_id = {c["id"]: norm(c["text"]) for c in chunks}
    for cl in claims:
        q = norm(cl.get("quote", ""))
        cid = cl.get("chunk_id")
        cl["score"] = 100
        if q and q in by_id.get(cid, ""):
            cl["status"] = "exact"
        elif q and any(q in t for t in by_id.values()):
            cl["status"] = "exact"
            cl["chunk_id"] = next(i for i, t in by_id.items() if q in t)
        else:
            best_id, best = (max(((i, fuzz.partial_ratio(q, t)) for i, t in by_id.items()),
                                 key=lambda x: x[1]) if q else (None, 0))
            cl["score"] = round(best)
            if best >= 90:
                cl["status"], cl["chunk_id"] = "fuzzy", best_id
            else:
                cl["status"] = "unverified"
        cl["verified"] = cl["status"] != "unverified"
    return claims


def judge(ticker, bull, bear):
    system = (
        f"You are an impartial judge of a bull vs bear debate on {ticker}. "
        "Score each side 0-10 on strength of evidence. Each claim has a status: "
        "'exact' means the quote is verbatim, 'fuzzy' means it is near-verbatim with minor "
        "wording differences (discount slightly), 'unverified' means it was not found in the "
        "filing (discount heavily). Do not give both sides a 9 or 10 unless the debate is "
        "truly that strong; use the full range. "
        'Return JSON only: {"winner":"bull|bear|draw","bull_score":0,"bear_score":0,"reasoning":"..."}')
    user = json.dumps({"bull": bull, "bear": bear}, indent=1)
    try:
        m = pick_judge_model()
        v = parse_json(call_llm(system, user, role="judge", model=m))
        v["judge_model"] = f"{JUDGE_PROVIDER}:{m}"
    except Exception as e:
        if not any(k in str(e) for k in ("model_not_found", "404", "does not exist")):
            raise
        v = parse_json(call_llm(system, user))
        v["judge_model"] = f"{PROVIDER}:{DEBATE_MODEL} (separate judge unavailable)"
    return v


def debate(ticker):
    chunks = chunk_filing(ticker, fetch_text(ticker))
    mkt = market_chunk(ticker)
    pool = chunks + ([mkt] if mkt else [])
    bull = verify(argue("bull", ticker, build_context(chunks, "bull", mkt)), pool)
    bear = verify(argue("bear", ticker, build_context(chunks, "bear", mkt)), pool)
    return {"bull": bull, "bear": bear, "verdict": judge(ticker, bull, bear), "market": mkt}


if __name__ == "__main__":
    print("judge model:", pick_judge_model())
    out = debate("AAPL")
    mark = {"exact": "✓", "fuzzy": "~", "unverified": "✗"}
    for side in ("bull", "bear"):
        print(f"\n{side.upper()}")
        for c in out[side]:
            print(" ", mark[c["status"]], c["claim"], f"[{c['chunk_id']}] (match {c['score']})")
            print("     >", c["quote"])
    print("\nVERDICT", out["verdict"])
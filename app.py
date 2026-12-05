import json, os, re, html
import streamlit as st
import streamlit.components.v1 as components
from edgar import fetch_text, get_cik, latest_10k
from agents import chunk_filing, build_context, argue, verify, judge, market_chunk

CACHE = "cache"
DEMO = "demo"
os.makedirs(CACHE, exist_ok=True)

POPULAR = ["AAPL", "MSFT", "NVDA", "GOOGL", "AMZN", "META", "TSLA", "AVGO", "NFLX", "AMD",
           "INTC", "QCOM", "ORCL", "CRM", "ADBE", "CSCO", "IBM", "UBER", "PYPL", "PLTR",
           "JPM", "BAC", "GS", "V", "MA", "WMT", "COST", "HD", "KO", "PEP", "MCD", "SBUX",
           "NKE", "DIS", "BA", "F", "GM", "XOM", "CVX", "PFE", "JNJ", "UNH", "LLY", "ABBV",
           "MRK", "T", "VZ"]
VALID = re.compile(r"[A-Z][A-Z0-9\-]{0,7}")


class UserMsg(Exception):
    pass


st.set_page_config(page_title="Bull vs Bear: the filing decides", layout="wide",
                   initial_sidebar_state="collapsed")

CSS = """<style>
@import url('https://fonts.googleapis.com/css2?family=Big+Shoulders+Display:wght@800&family=IBM+Plex+Mono:wght@400;500&family=IBM+Plex+Sans:wght@400;500&display=swap');
:root{--bg:#F2F3EF;--ink:#12151A;--mut:#444C55;--line:#C9CDC6;--panel:#FBFBF9;--bull:#2450F5;--bear:#D9400F;--amb:#946000;--ease:cubic-bezier(.2,.8,.2,1)}
@media (prefers-color-scheme:dark){:root:not([data-theme="light"]){--bg:#0E1013;--ink:#ECEDEA;--mut:#8D949D;--line:#262A2F;--panel:#14171B;--bull:#7C9CFF;--bear:#FF7448;--amb:#F2C14E}}
:root[data-theme="dark"]{--bg:#0E1013;--ink:#ECEDEA;--mut:#8D949D;--line:#262A2F;--panel:#14171B;--bull:#7C9CFF;--bear:#FF7448;--amb:#F2C14E}
::view-transition-old(root),::view-transition-new(root){animation:none;mix-blend-mode:normal}
[data-testid="stHeader"],[data-testid="stToolbar"],#MainMenu,footer{display:none!important}
.stApp{background:var(--bg)!important;color:var(--ink)}
.block-container{padding:0 clamp(16px,4vw,48px) 40px!important;max-width:none!important}
.stApp .bb{font:400 17px/1.55 'IBM Plex Sans',system-ui,sans-serif;color:var(--ink)}
.stApp .bb p,.stApp .bb li{color:inherit}
.stApp .bb h1,.stApp .bb h2,.stApp .bb h3{padding:0!important;letter-spacing:normal}
.top{display:flex;justify-content:space-between;align-items:center;gap:12px;padding:14px 0;border-bottom:1px solid var(--line);font:500 12px 'IBM Plex Mono',monospace;letter-spacing:.06em;text-transform:uppercase}
.slot{min-width:84px;text-align:right}
.theme-btn{font:500 12px 'IBM Plex Mono',monospace;letter-spacing:.06em;text-transform:uppercase;background:none;color:var(--ink);border:1px solid var(--line);padding:6px 10px;min-height:32px;cursor:pointer;transition:background .2s,color .2s}
.theme-btn:hover{background:var(--ink);color:var(--bg)}
.stApp .bb h1.hero{margin:clamp(40px,8vw,112px) 0 0!important;font:800 clamp(54px,13vw,184px)/.84 'Big Shoulders Display',Impact,sans-serif;text-transform:uppercase;letter-spacing:-.01em}
.hero .b{color:var(--bull)}.hero .r{color:var(--bear)}
[data-testid="stForm"]{border:0!important;padding:0!important;max-width:560px;margin-top:clamp(28px,4vw,48px)}
[data-testid="stTextInput"] div[data-baseweb="input"],[data-testid="stTextInput"] div[data-baseweb="base-input"],[data-testid="stTextInput"] input{background:var(--panel)!important;color:var(--ink)!important;-webkit-text-fill-color:var(--ink)!important;caret-color:var(--ink);border-radius:0!important}
[data-testid="stTextInput"] div[data-baseweb="input"]{border:1px solid var(--ink)!important}
[data-testid="stTextInput"] input{font:500 18px 'IBM Plex Mono',monospace!important;text-transform:uppercase;min-height:48px}
[data-testid="stSelectbox"] [data-baseweb="select"],[data-testid="stSelectbox"] [data-baseweb="select"] > div,[data-testid="stSelectbox"] [data-baseweb="select"] > div > div,[data-testid="stSelectbox"] [data-baseweb="select"] input{background:var(--panel)!important;border-radius:0!important}
[data-testid="stSelectbox"] [data-baseweb="select"] > div{border:1px solid var(--ink)!important;min-height:48px}
[data-testid="stSelectbox"] [data-baseweb="select"] *{color:var(--ink)!important;-webkit-text-fill-color:var(--ink)!important;font-family:'IBM Plex Mono',monospace!important;font-weight:500;font-size:18px;text-transform:uppercase}
[data-testid="stSelectbox"] input{caret-color:var(--ink)}
[data-testid="stSelectbox"] input::placeholder{color:var(--mut)!important;-webkit-text-fill-color:var(--mut)!important;opacity:1;font-size:14px;text-transform:none}
[data-testid="stSelectbox"] svg{fill:var(--ink)!important;color:var(--ink)!important}
div[data-baseweb="popover"] *{background:var(--panel)!important;color:var(--ink)!important;font-family:'IBM Plex Mono',monospace!important;border-radius:0!important}
div[data-baseweb="popover"] li:hover,div[data-baseweb="popover"] li[aria-selected="true"]{background:var(--line)!important}
[data-testid="stFormSubmitButton"] button{width:100%;min-height:48px;border-radius:0;background:var(--ink)!important;color:var(--bg)!important;border:1px solid var(--ink)!important;font:500 14px 'IBM Plex Mono',monospace;letter-spacing:.06em;text-transform:uppercase;transition:translate .15s var(--ease)}
[data-testid="stFormSubmitButton"] button:hover{translate:0 -2px}
[data-testid="stFormSubmitButton"] button:active{translate:0 1px}
[data-testid="stFormSubmitButton"] button p{font:inherit;color:inherit}
.note{margin:6px 0 0;min-height:1.5em;font:400 12.5px 'IBM Plex Mono',monospace;color:var(--mut)}
.stApp .bb .msg{margin:10px 0 0;padding:12px 16px;max-width:560px;background:var(--panel);border:1px solid var(--line);border-left:3px solid var(--bear);font:400 14px/1.5 'IBM Plex Mono',monospace;color:var(--ink)}
.rail{display:flex;flex-wrap:wrap;gap:6px 22px;list-style:none;margin:18px 0 28px;padding:0;font:400 12px 'IBM Plex Mono',monospace;letter-spacing:.04em;text-transform:uppercase;color:var(--mut)}
.rail li{display:flex;align-items:center;gap:8px;transition:color .3s}
.rail li::before{content:"";width:9px;height:9px;border:1.5px solid currentColor;border-radius:50%;transition:background .3s}
.rail li.done{color:var(--ink)}.rail li.done::before{background:var(--ink)}
.verdict{display:grid;grid-template-columns:minmax(260px,1fr) 1fr;gap:clamp(20px,4vw,64px);align-items:center;padding:clamp(32px,5vw,72px) 0;border-top:1px solid var(--line)}
.verdict>div{min-width:0}
.verdict svg{width:100%;max-width:520px;height:auto;color:var(--ink)}
.beam{transform-box:view-box;transform-origin:210px 90px;animation:tip 1.6s cubic-bezier(.3,1.5,.4,1) both,sway 6s ease-in-out 1.8s infinite alternate}
@keyframes tip{from{transform:rotate(6deg)}to{transform:rotate(var(--tilt))}}
@keyframes sway{from{transform:rotate(var(--tilt))}to{transform:rotate(calc(var(--tilt) + .8deg))}}
.stApp .bb p.kicker{font:500 12px 'IBM Plex Mono',monospace!important;letter-spacing:.08em;text-transform:uppercase;color:var(--mut);margin:0 0 12px!important}
.stApp .bb p.word{margin:0!important;padding:.06em .1em 0 0;display:inline-block;font:800 clamp(88px,15vw,220px)/.92 'Big Shoulders Display',Impact,sans-serif!important;text-transform:uppercase;letter-spacing:.005em;overflow:visible}
.stApp .bb p.why{font:400 17px/1.55 'IBM Plex Sans',sans-serif!important;max-width:56ch;margin:0}
.scores{display:flex;gap:40px;margin:28px 0 26px;font:500 13px 'IBM Plex Mono',monospace;color:var(--ink)}
.scores b{display:block;font:800 44px/1.1 'Big Shoulders Display',Impact,sans-serif;margin-bottom:8px}
.scores .s1 b{color:var(--bull)}.scores .s2 b{color:var(--bear)}
.mkt{display:flex;flex-wrap:wrap;gap:8px 28px;padding:0 0 28px;font:400 12px 'IBM Plex Mono',monospace;color:var(--mut);text-transform:uppercase;letter-spacing:.04em}
.mkt b{display:block;font:500 18px 'IBM Plex Mono',monospace;color:var(--ink);letter-spacing:0;text-transform:none}
.rule{border-top:1px solid var(--line);margin-bottom:clamp(24px,4vw,56px)}
.stApp .bb.col h2{margin:0 0 18px!important;font:800 clamp(32px,4.5vw,56px)/1 'Big Shoulders Display',Impact,sans-serif;text-transform:uppercase;display:flex;align-items:baseline;gap:12px}
.col h2 small{font:400 12px 'IBM Plex Mono',monospace;letter-spacing:.06em;color:var(--mut)}
.ex{position:relative;margin:0 0 16px;padding:20px;background:var(--panel);border:1px solid var(--line);border-top:3px solid var(--side);animation:rise .5s var(--ease) both;animation-delay:calc(var(--i)*90ms)}
@keyframes rise{from{opacity:0;translate:0 14px}to{opacity:1;translate:0 0}}
.stApp .bb .ex h3{margin:0 96px 8px 0!important;font:500 17px/1.4 'IBM Plex Sans',sans-serif;color:var(--ink)}
.meta{display:flex;align-items:center;gap:10px;font:400 12.5px 'IBM Plex Mono',monospace;color:var(--mut)}
.meter{width:64px;height:4px;background:var(--line)}.meter i{display:block;height:100%;background:var(--side)}
.stApp .bb .ex blockquote{margin:14px 0 0;padding:0 0 0 12px;border-left:2px solid var(--side);font:400 13.5px/1.65 'IBM Plex Mono',monospace;overflow-wrap:anywhere;color:var(--ink)!important;opacity:1!important}
.stamp{position:absolute;top:16px;right:16px;padding:3px 8px;font:500 11px 'IBM Plex Mono',monospace;letter-spacing:.12em;text-transform:uppercase;border:2px solid var(--ink);rotate:-3deg;opacity:0;animation:stamp .45s var(--ease) both;animation-delay:calc(var(--i)*90ms + 250ms)}
@keyframes stamp{0%{opacity:0;scale:1.9;rotate:-10deg}60%{opacity:1;scale:.94;rotate:-3deg}100%{opacity:1;scale:1;rotate:-3deg}}
.near .stamp{border-style:dashed;border-color:var(--amb);color:var(--amb)}
.none .stamp{background:var(--ink);color:var(--bg)}
.stApp .bb .none blockquote{border-left-style:dashed;color:var(--mut)!important}
.foot{padding:24px 0 8px;border-top:1px solid var(--line);font:400 12px/1.7 'IBM Plex Mono',monospace;color:var(--mut)}
.foot p{margin:0 0 6px}
@media (max-width:820px){.verdict{grid-template-columns:1fr}.stApp .bb .ex h3{margin-right:0!important;padding-top:30px!important}}
@media (prefers-reduced-motion:reduce){*,*::before,*::after{animation:none!important;transition:none!important}.stamp{opacity:1}.beam{transform:rotate(var(--tilt))}}
</style>"""

INK = r"""
<script>
(function(){
  const P = window.parent, D = P.document, root = D.documentElement;
  const reduced = P.matchMedia('(prefers-reduced-motion: reduce)').matches;
  const current = () => root.dataset.theme || (P.matchMedia('(prefers-color-scheme: dark)').matches ? 'dark' : 'light');

  function bleed(x, y, next){
    const apply = () => { root.dataset.theme = next; };
    if (!D.startViewTransition || reduced) return apply();
    const R = Math.hypot(Math.max(x, P.innerWidth - x), Math.max(y, P.innerHeight - y)) * 1.25;
    const N = 72, F = 48, ph = [0,1,2].map(() => Math.random() * 6.283), frames = [];
    for (let f = 0; f <= F; f++) {
      const t = f / F, base = R * (1 - Math.pow(1 - t, 3)), pts = [];
      for (let i = 0; i < N; i++) {
        const a = i / N * 6.2832;
        const n = Math.sin(a*3 + ph[0] + t*2)*.5 + Math.sin(a*5 + ph[1] - t*3)*.3 + Math.sin(a*9 + ph[2] + t*4)*.2;
        const k = 1 + n * .22 * (1 - t*.6);
        pts.push((x + Math.cos(a)*base*k) + 'px ' + (y + Math.sin(a)*base*k) + 'px');
      }
      frames.push({clipPath: 'polygon(' + pts.join(',') + ')'});
    }
    const vt = D.startViewTransition(apply);
    vt.ready.then(() => root.animate(frames, {duration: 1100, easing: 'linear', pseudoElement: '::view-transition-new(root)'}));
  }

  function ensure(){
    const slot = D.getElementById('theme-slot');
    if (!slot || slot.querySelector('.theme-btn')) return;
    const b = D.createElement('button');
    b.className = 'theme-btn'; b.type = 'button'; b.textContent = 'Theme';
    b.setAttribute('aria-label', 'Switch light and dark theme');
    b.addEventListener('click', e => {
      const r = b.getBoundingClientRect();
      bleed(e.clientX || r.left + r.width / 2, e.clientY || r.top + r.height / 2,
            current() === 'dark' ? 'light' : 'dark');
    });
    slot.appendChild(b);
  }

  D.querySelectorAll('.theme-btn').forEach(b => b.remove());
  if (P.__inkObs) P.__inkObs.disconnect();
  ensure();
  P.__inkObs = new P.MutationObserver(ensure);
  P.__inkObs.observe(D.body, {childList: true, subtree: true});
})();
</script>
"""

STEPS = ["Fetch 10-K", "Split sections", "Bull argues", "Bear argues", "Judge rules"]
HINT = "Type any US-listed ticker and press Enter, or open the list. Works for companies that file a 10-K."


def t(s):
    # escape HTML and neutralise $ so Streamlit never reads quotes as LaTeX
    return html.escape(str(s)).replace("$", "&#36;")


def rail_html(n):
    lis = "".join(f'<li class="{"done" if i < n else ""}">{s}</li>' for i, s in enumerate(STEPS))
    return f'<div class="bb"><ol class="rail" aria-label="Pipeline">{lis}</ol></div>'


def exhibit(c, i):
    s = c.get("status") or ("exact" if c.get("verified") else "unverified")
    cls = {"exact": "", "fuzzy": " near", "unverified": " none"}[s]
    label = {"exact": "Exact", "fuzzy": "Near", "unverified": "Not found"}[s]
    score = c.get("score", 100)
    return (f'<article class="ex{cls}" style="--i:{i}"><span class="stamp">{label}</span>'
            f'<h3>{t(c["claim"])}</h3>'
            f'<div class="meta">{t(c["chunk_id"])}<span class="meter"><i style="width:{score}%"></i></span>match {score}%</div>'
            f'<blockquote>{t(c["quote"])}</blockquote></article>')


def column(title, side, claims):
    cards = "".join(exhibit(c, i) for i, c in enumerate(claims))
    return (f'<div class="bb col" style="--side:var(--{side})"><h2>{title} <small>{len(claims)} exhibits</small></h2>'
            f'{cards}</div>')


def market_html(m):
    if not m:
        return ""
    cells = "".join(f"<div>{t(k)}<b>{t(v)}</b></div>" for k, v in m["stats"])
    return f'<div class="bb"><div class="mkt">{cells}</div></div>'


def verdict_html(v):
    bs, rs = v.get("bull_score", 0), v.get("bear_score", 0)
    w = str(v.get("winner", "draw")).lower()
    try:
        tilt = max(-12, min(12, -(float(bs) - float(rs)) * 5))
    except (TypeError, ValueError):
        tilt = 0
    color = {"bull": "var(--bull)", "bear": "var(--bear)"}.get(w, "var(--ink)")
    svg = f"""<svg viewBox="0 0 420 250" role="img" aria-label="Scale: bull {bs}, bear {rs}">
<path d="M210 90 L176 232 H244 Z" fill="none" stroke="currentColor" stroke-width="2"/>
<line x1="140" y1="232" x2="280" y2="232" stroke="currentColor" stroke-width="2"/>
<g class="beam">
<line x1="30" y1="90" x2="390" y2="90" stroke="currentColor" stroke-width="4" stroke-linecap="round"/>
<circle cx="210" cy="90" r="7" fill="currentColor"/>
<line x1="30" y1="90" x2="30" y2="150" stroke="currentColor" stroke-width="1.5"/>
<path d="M0 150 H60 L50 174 H10 Z" fill="var(--bull)"/>
<text x="30" y="200" text-anchor="middle" font-family="IBM Plex Mono,monospace" font-size="13" fill="currentColor">BULL {t(bs)}</text>
<line x1="390" y1="90" x2="390" y2="150" stroke="currentColor" stroke-width="1.5"/>
<path d="M360 150 H420 L410 174 H370 Z" fill="var(--bear)"/>
<text x="390" y="200" text-anchor="middle" font-family="IBM Plex Mono,monospace" font-size="13" fill="currentColor">BEAR {t(rs)}</text>
</g></svg>""".replace("\n", "")
    return (f'<div class="bb"><section class="verdict" style="--tilt:{tilt}deg">{svg}<div>'
            f'<p class="kicker">Verdict</p><p class="word" style="color:{color}">{t(w)}</p>'
            f'<div class="scores"><div class="s1"><b>{t(bs)}/10</b>bull score</div>'
            f'<div class="s2"><b>{t(rs)}/10</b>bear score</div></div>'
            f'<p class="why">{t(v.get("reasoning", ""))}</p></div></section></div>')


def clean(raw):
    return (raw or "").strip().upper().replace(".", "-").replace(" ", "")


def check_ticker(tk):
    """Return None if the ticker can be debated, otherwise a message for the user."""
    try:
        cik = get_cik(tk)
    except Exception:
        return "Could not reach SEC EDGAR right now. Try again in a moment."
    if not cik:
        return (f"Stock not available: {tk} isn't a US-listed company in SEC records. "
                "Check the symbol, or pick one from the list.")
    try:
        if not latest_10k(cik):
            return (f"Not available: {tk} has no 10-K filing. Foreign companies, funds and ETFs "
                    "file other forms, so this tool can't read them.")
    except Exception:
        return "Could not reach SEC EDGAR right now. Try again in a moment."
    return None


def ticker_input():
    cached = sorted({f[:-5] for d in (CACHE, DEMO) if os.path.isdir(d)
                     for f in os.listdir(d) if f.endswith(".json")})
    options = POPULAR + [c for c in cached if c not in POPULAR]
    try:
        return st.selectbox("Ticker", options, index=None, accept_new_options=True,
                            placeholder="Type a ticker or pick one", label_visibility="collapsed")
    except TypeError:  # older Streamlit without accept_new_options
        return st.text_input("Ticker", label_visibility="collapsed", max_chars=8,
                             placeholder="Type a ticker, e.g. AAPL")


st.markdown(CSS, unsafe_allow_html=True)
st.markdown('<div class="bb"><div class="top"><span>Bull / Bear</span><span>SEC EDGAR · latest 10-K</span>'
            '<span class="slot" id="theme-slot"></span></div>'
            '<h1 class="hero"><span class="b">Bull</span> says buy.<br><span class="r">Bear</span> says sell.'
            '<br>The filing decides.</h1></div>', unsafe_allow_html=True)
components.html(INK, height=0)

with st.form("run"):
    c1, c2 = st.columns([3, 1.3])
    with c1:
        raw = ticker_input()
    go = c2.form_submit_button("Start debate")

rail_ph = st.empty()
note_ph = st.empty()
rail_ph.markdown(rail_html(0), unsafe_allow_html=True)


def say(text, err=False):
    cls = "msg" if err else "note"
    note_ph.markdown(f'<div class="bb"><div class="{cls}">{t(text)}</div></div>', unsafe_allow_html=True)


def run_debate(ticker):
    say("Running...")
    text = fetch_text(ticker)
    rail_ph.markdown(rail_html(1), unsafe_allow_html=True)
    chunks = chunk_filing(ticker, text)
    if not any(c["item"] == "7" for c in chunks) or not any(c["item"] == "1A" for c in chunks):
        raise UserMsg(f"Not available: couldn't find the Risk Factors or MD&A sections in {ticker}'s "
                      "latest 10-K, so this filing's layout isn't supported yet.")
    mkt = market_chunk(ticker)
    pool = chunks + ([mkt] if mkt else [])
    rail_ph.markdown(rail_html(2), unsafe_allow_html=True)
    bull = verify(argue("bull", ticker, build_context(chunks, "bull", mkt)), pool)
    rail_ph.markdown(rail_html(3), unsafe_allow_html=True)
    bear = verify(argue("bear", ticker, build_context(chunks, "bear", mkt)), pool)
    rail_ph.markdown(rail_html(4), unsafe_allow_html=True)
    verdict = judge(ticker, bull, bear)
    rail_ph.markdown(rail_html(5), unsafe_allow_html=True)
    return {"bull": bull, "bear": bear, "verdict": verdict, "market": mkt}


out = None
if not go:
    say(HINT)
else:
    tk = clean(raw)
    if not tk:
        say("Pick a ticker from the list or type one first.", err=True)
    elif not VALID.fullmatch(tk):
        say(f"Stock not available: \"{tk}\" doesn't look like a ticker symbol. Try something like AAPL.", err=True)
    else:
        path = os.path.join(CACHE, f"{tk}.json")
        demo_path = os.path.join(DEMO, f"{tk}.json")
        src = path if os.path.exists(path) else (demo_path if os.path.exists(demo_path) else None)
        try:
            if src:
                with open(src, encoding="utf-8") as f:
                    out = json.load(f)
                rail_ph.markdown(rail_html(5), unsafe_allow_html=True)
                say("Loaded saved result.")
            else:
                problem = check_ticker(tk)
                if problem:
                    say(problem, err=True)
                else:
                    out = run_debate(tk)
                    with open(path, "w", encoding="utf-8") as f:
                        json.dump(out, f, ensure_ascii=False, indent=1)
                    say("Debate finished.")
        except UserMsg as e:
            out = None
            rail_ph.markdown(rail_html(0), unsafe_allow_html=True)
            say(str(e), err=True)
        except Exception as e:
            out = None
            rail_ph.markdown(rail_html(0), unsafe_allow_html=True)
            say(f"Something went wrong running the debate for {tk}: {e}", err=True)

if out:
    st.markdown(verdict_html(out["verdict"]), unsafe_allow_html=True)
    st.markdown(market_html(out.get("market")), unsafe_allow_html=True)
    st.markdown('<div class="bb"><div class="rule"></div></div>', unsafe_allow_html=True)
    left, right = st.columns(2, gap="large")
    left.markdown(column("Bull case", "bull", out["bull"]), unsafe_allow_html=True)
    right.markdown(column("Bear case", "bear", out["bear"]), unsafe_allow_html=True)

st.markdown('<div class="bb"><div class="foot">'
            '<p>Exact: the quote appears word for word in the filing. Near: minor wording difference. '
            'Not found: the quote does not appear as one passage in the filing.</p>'
            '<p>Student project, not financial advice. Agents argue from excerpts of the latest 10-K '
            'and a market data snapshot.</p>'
            '</div></div>', unsafe_allow_html=True)
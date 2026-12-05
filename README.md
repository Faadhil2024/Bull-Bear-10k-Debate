# Bull vs Bear: an AI debate you can audit

Two LLM agents argue the bull and bear case for a US stock using only passages from its latest 10-K. A separate model judges. Every quote an agent cites is checked against the filing, so made-up evidence gets caught and penalized.

![Demo](docs/demo.gif)

![Light mode](docs/screenshot-light.jpeg)
![Dark mode](docs/screenshot-dark.jpeg)

**Live demo:** coming soon

## What it does
1. Pulls the latest 10-K from SEC EDGAR and splits it into Risk Factors, MD&A and Financials.
2. Picks the most relevant passages for each side with keyword scoring.
3. Adds a market snapshot (price, P/E, 52-week range) from yfinance.
4. The bull and bear agents each make four arguments, each with a verbatim quote and a source ID.
5. A separate judge model scores both sides from 0 to 10.

## The part I care about: quote verification
LLMs paraphrase, trim and sometimes invent quotes. Every quote is matched against the filing text and labeled:

| Label | Meaning |
|---|---|
| Exact | the quote appears word for word |
| Near | minor wording difference (fuzzy match of 90% or more) |
| Not found | the quote does not appear in the filing, and the judge discounts it |

Real failures this caught while building: a model changing "time-consuming" to "time-consistent" inside a "verbatim" quote, and two separate sentences stitched together with an ellipsis.

## Results
_Evaluation coming soon._

## Known limits
- Works only for US companies that file a 10-K. Foreign filers, ETFs and funds are rejected with a clear message.
- Tested on AAPL, NVDA, TSLA, GOOGL and JPM. Other filings may lay out their sections differently.
- Verification proves a quote exists, not that it supports the claim. A claim-support check is the next step.
- The agents see a few selected passages, not the whole filing, because of free-tier token limits.
- Verdicts are not predictions and this is not financial advice.

## Run it locally
```
git clone https://github.com/Faadhil2024/Bull-Bear-10k-Debate.git
cd Bull-Bear-10k-Debate
python -m venv venv
venv\Scripts\activate
pip install -r requirements.txt
copy .env.example .env
python -m streamlit run app.py
```
Edit `.env` and set your `GROQ_API_KEY` and `SEC_USER_AGENT` (the SEC asks automated tools to identify themselves, in the form `Your Name your@email.com`). Optionally set `JUDGE_MODEL`; otherwise a separate chat model is picked from your Groq account.

## Stack
Python, Streamlit, SEC EDGAR, Groq (gpt-oss-120b for the debate, a separate Qwen model for judging), yfinance, rapidfuzz.

## Files
- `edgar.py` fetches filings
- `chunk.py` splits them into sections
- `agents.py` retrieval, debate, verification and judging
- `app.py` the Streamlit interface, including a light/dark toggle with an ink-bleed transition
# edgar.py
import os
import requests
from bs4 import BeautifulSoup
from dotenv import load_dotenv

load_dotenv()
H = {"User-Agent": os.getenv("SEC_USER_AGENT", "Your Name your@email.com")}

def get_cik(ticker):
    data = requests.get("https://www.sec.gov/files/company_tickers.json", headers=H).json()
    for v in data.values():
        if v["ticker"] == ticker.upper():
            return str(v["cik_str"]).zfill(10)

def latest_10k(cik):
    r = requests.get(f"https://data.sec.gov/submissions/CIK{cik}.json", headers=H).json()["filings"]["recent"]
    for i, form in enumerate(r["form"]):
        if form == "10-K":
            return r["accessionNumber"][i], r["primaryDocument"][i]

def fetch_text(ticker):
    cik = get_cik(ticker)
    acc, doc = latest_10k(cik)
    url = f"https://www.sec.gov/Archives/edgar/data/{int(cik)}/{acc.replace('-', '')}/{doc}"
    html = requests.get(url, headers=H).text
    soup = BeautifulSoup(html, "html.parser")
    for tag in soup.find_all("ix:header"):
        tag.decompose()
    for tag in soup.find_all(style=lambda s: s and "display:none" in s.replace(" ", "")):
        tag.decompose()
    return soup.get_text(" ", strip=True)

if __name__ == "__main__":
    t = fetch_text("AAPL")
    print(len(t), t[:500])
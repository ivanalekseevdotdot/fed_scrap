import os
import re
import requests
import pandas as pd
from bs4 import BeautifulSoup
from urllib.parse import urljoin

BASE = "https://www.federalreserve.gov"
OUT_DIR = "fomc_statements_2000_2006"
os.makedirs(OUT_DIR, exist_ok=True)

YEARS = range(2000, 2007)  # 2000–2006 inclusive

PHRASES = {
    "cons_period": {
        "patterns": [
            "considerable period",
        ],
        "label": "cons. period",
    },
    "patient_in_rem": {
        "patterns": [
            "patient in removing its policy accommodation",
        ],
        "label": "patient in rem.",
    },
    "m_pace": {
        "patterns": [
            "pace that is likely to be measured",
            "measured pace",
        ],
        "label": "m. pace",
    },
    "m_policy_firm": {
        "patterns": [
            "measured policy firming",
        ],
        "label": "m. policy firm.",
    },
    "f_policy_firm": {
        "patterns": [
            "further policy firming",   # also hits "some further policy firming"
        ],
        "label": "f. policy firm.",
    },
}

def clean_text(s: str) -> str:
    s = s.lower()
    s = re.sub(r"\s+", " ", s)
    return s.strip()

for y in YEARS:
    year_url = f"{BASE}/monetarypolicy/fomchistorical{y}.htm"
    print("Year page:", year_url)
    r = requests.get(year_url)
    r.raise_for_status()
    soup = BeautifulSoup(r.text, "html.parser")

    for a in soup.find_all("a", href=True):
        text = a.get_text(strip=True).lower()
        href = a["href"]
        if text == "statement" and "monetary" in href:
            stmt_url = urljoin(BASE, href)
            print("  -> downloading", stmt_url)
            stmt = requests.get(stmt_url)
            stmt.raise_for_status()
            ssoup = BeautifulSoup(stmt.text, "html.parser")

            article = ssoup.find(id="article")
            if article is not None:
                full_text = article.get_text(separator=" ", strip=True)
            else:
                full_text = ssoup.get_text(separator=" ", strip=True)

            # extract 8-digit date from URL (works for .../20030506/default.htm and .../20060629a.htm)
            m = re.search(r"(\d{8})", href)
            if not m:
                print("     !! could not parse date from", href)
                continue
            date_raw = m.group(1)
            date_fmt = f"{date_raw[:4]}-{date_raw[4:6]}-{date_raw[6:8]}"

            out_path = os.path.join(OUT_DIR, f"{date_fmt}.txt")
            with open(out_path, "w", encoding="utf-8") as f:
                f.write(full_text)
            print("     saved as", out_path)

rows = []

for fname in sorted(os.listdir(OUT_DIR)):
    if not fname.endswith(".txt"):
        continue

    date = fname.replace(".txt", "")  # YYYY-MM-DD

    with open(os.path.join(OUT_DIR, fname), "r", encoding="utf-8") as f:
        text_raw = f.read()

    text_clean = clean_text(text_raw)

    phrase_counts = {}

    for key, info in PHRASES.items():
        patterns = [p.lower() for p in info["patterns"]]

        # total count of any of the patterns in the whole statement
        count = 0
        for pat in patterns:
            count += text_clean.count(pat)
        phrase_counts[key] = count

    fg_count = sum(phrase_counts.values())

    row = {
        "date": date,
        "fg_count": fg_count,
    }
    for key in PHRASES.keys():
        row[f"{key}_count"] = phrase_counts[key]

    rows.append(row)

df = pd.DataFrame(rows).sort_values("date")
df["p_t"] = df["fg_count"]

print("\nFull data preview (first 10 rows):")
print(df.head(10))

print("\nFirst rows with fg_count > 0:")
print(df[df["fg_count"] > 0].head(10))

df_display = df[["date", "p_t"]].copy()

for key, info in PHRASES.items():
    label = info["label"]
    c_col = f"{key}_count"

    def make_cell(row):
        return str(int(row[c_col]))

    df_display[label] = df.apply(make_cell, axis=1)

latex_table = df_display.to_latex(
    index=False,
    column_format="l" + "r" * (df_display.shape[1] - 1),
    caption="Forward-guidance language index $p_t$ and phrase counts by FOMC statement, 2000--2006.",
    label="tab:fg_language"
)

print("\n\n===== LaTeX table =====\n")
print(latex_table)
from fastapi import FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from typing import List
import httpx
from bs4 import BeautifulSoup
import re
import urllib.parse

app = FastAPI(title="Country Outline API")

# Enable CORS for all origins (GET allowed)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["GET"],
    allow_headers=["*"],
)

WIKI_BASE = "https://en.wikipedia.org/wiki/"

def country_to_url(country: str) -> str:
    # Trim, title-case common names, replace spaces with underscores, URL-encode safely
    slug = country.strip().replace(" ", "_")
    # Let Wikipedia handle capitalization/redirects; just URL-encode non-ASCII
    return WIKI_BASE + urllib.parse.quote(slug, safe="_()'’,-")

def extract_headings(html: str) -> List[str]:
    soup = BeautifulSoup(html, "html.parser")
    # Main content area
    content = soup.find("div", id="mw-content-text")
    if not content:
        return []

    # Collect h1..h6 in order, but ignore table of contents & side boxes
    headings = []
    for tag in content.find_all(re.compile(r"^h[1-6]$")):
        # Clean text: remove [edit] or footnote markers
        text = re.sub(r"\[\s*edit\s*\]|\[\d+\]", "", tag.get_text(strip=True))
        if text:
            level = int(tag.name[1])
            headings.append(("#" * level) + " " + text)
    return headings

def make_markdown(country: str, headings: List[str]) -> str:
    # Ensure top block with contents and H1 country title
    lines = ["## Contents", f"# {country}"]
    # If the first heading is already the page title, we don’t duplicate it
    # Just append remaining headings as-is
    lines.extend(headings)
    return "\n\n".join(lines) + "\n"

@app.get("/api/outline")
async def outline(country: str = Query(..., description="Country name, e.g., Vanuatu")):
    url = country_to_url(country)
    # Fetch Wikipedia HTML
    async with httpx.AsyncClient(timeout=20) as client:
        r = await client.get(url, headers={
            "User-Agent": "Mozilla/5.0 (CountryOutlineBot; +https://example.com)"
        })
    if r.status_code == 404:
        raise HTTPException(status_code=404, detail=f"Wikipedia page not found for '{country}'")
    if r.status_code >= 400:
        raise HTTPException(status_code=502, detail=f"Upstream error from Wikipedia ({r.status_code})")

    headings = extract_headings(r.text)
    if not headings:
        # Some pages render most content in sections; try fallback extracting from entire soup
        soup = BeautifulSoup(r.text, "html.parser")
        headings = []
        for tag in soup.find_all(re.compile(r"^h[1-6]$")):
            text = re.sub(r"\[\s*edit\s*\]|\[\d+\]", "", tag.get_text(strip=True))
            if text:
                level = int(tag.name[1])
                headings.append(("#" * level) + " " + text)

    markdown = make_markdown(country, headings)
    return {"country": country, "source": url, "outline_markdown": markdown}

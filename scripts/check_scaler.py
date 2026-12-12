#!/usr/bin/env python3
"""Daily check of SST's official pages, run by GitHub Actions.

1. Reads the intake rounds from the admission page (deadline and NSET date
   for every listed intake, plus result, interview and final-offer dates
   for the featured one) and writes them to rounds.json. The website and
   the code email both read that file.
2. Checks that the facts the website quotes still appear on the official
   pages. If one has changed, or the dates can't be read, it exits with
   status 1 so GitHub emails the repo owner.

Standard library only.
"""
import datetime as dt
import json
import os
import re
import sys
import urllib.request
from html.parser import HTMLParser
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
ROUNDS_FILE = ROOT / "rounds.json"
ADMISSION = "https://www.scaler.com/school-of-technology/admission/"
FAQ = "https://www.scaler.com/school-of-technology/faq/"
IST = dt.timezone(dt.timedelta(hours=5, minutes=30))
USER_AGENT = "Mozilla/5.0 (compatible; sst-honestly-date-check/1.0; +https://github.com/ssthonestly/ssthonestly.github.io)"

# (page, text that must appear, what the website says because of it)
WATCHED_FACTS = [
    (ADMISSION, "₹ 1000/-", "Application fee is ₹1,000"),
    (FAQ, "50% discount on the application fee", "A referral gives 50% off the application fee"),
    (ADMISSION, "90-minute online test", "The NSET is 90 minutes"),
    (ADMISSION, "92%ile", "JEE fast track starts at 92 percentile"),
    (ADMISSION, "1430+", "SAT fast track is 1430+"),
    (ADMISSION, "thrice in an academic year", "Up to 3 NSET attempts a year"),
    (ADMISSION, "AI version of Anshuman Singh", "First interview is with an AI version of the co-founder"),
    (ADMISSION, "₹23.88 lakh", "CS & AI costs ₹23.88 lakh in total"),
    (ADMISSION, "upto 100% scholarship", "Scholarships go up to 100%"),
    (ADMISSION, "certificate-based program", "SST itself gives a certificate, not a degree"),
    # Facts on the NSET guide and fees pages
    (ADMISSION, "₹24.88 lakh", "AI & Business costs ₹24.88 lakh in total"),
    (ADMISSION, "Security Deposit: ₹25,000", "₹25,000 refundable security deposit"),
    (ADMISSION, "Triple (₹1.36L), Double (₹1.69L), Large Double (₹1.95L)", "Room prices"),
    (ADMISSION, "Optional Bus Fee: ₹15,000 per semester", "Bus costs ₹15,000 a semester"),
    (ADMISSION, "₹3.86 lakh", "IIT Madras parallel degree is about ₹3.86 lakh"),
    (ADMISSION, "₹4.6 lakh", "BITS parallel degree is about ₹4.6 lakh"),
    (ADMISSION, "Born on or after July 1, 2007", "Eligibility: born on or after 1 July 2007"),
    (FAQ, "below ₹5 LPA", "Need-based scholarships need a family income under ₹5 lakh a year"),
    (FAQ, "₹200", "Rescheduling the NSET costs ₹200"),
    (ADMISSION, "video essay", "Registration includes a video essay"),
    (FAQ, "typically released within 2 weeks", "NSET results usually come within 2 weeks"),
]

MONTHS = {m: i for i, m in enumerate(
    ["january", "february", "march", "april", "may", "june", "july",
     "august", "september", "october", "november", "december"], start=1)}


class _Text(HTMLParser):
    SKIP = {"script", "style", "noscript", "svg", "head"}
    BREAK = {"p", "div", "li", "h1", "h2", "h3", "h4", "h5", "h6", "tr", "td", "th",
             "br", "section", "article", "summary", "details", "ul", "ol", "table", "button"}

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.skipping = 0
        self.parts = []

    def handle_starttag(self, tag, attrs):
        if tag in self.SKIP:
            self.skipping += 1
        if tag in self.BREAK:
            self.parts.append("\n")

    def handle_endtag(self, tag):
        if tag in self.SKIP and self.skipping:
            self.skipping -= 1
        if tag in self.BREAK:
            self.parts.append("\n")

    def handle_data(self, data):
        if not self.skipping:
            text = " ".join(data.replace("\xa0", " ").split())
            if text:
                self.parts.append(text + " ")


def page_lines(url):
    request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(request, timeout=30) as response:
        html = response.read().decode("utf-8", errors="replace")
    parser = _Text()
    parser.feed(html)
    lines, previous = [], None
    for line in "".join(parser.parts).split("\n"):
        line = line.strip()
        if line and line != previous:
            lines.append(line)
        previous = line
    return lines


def parse_day(text):
    """'9th January 2027', '13th January 2027 onwards' or '2027-01-16' -> date."""
    iso = re.search(r"(\d{4})-(\d{2})-(\d{2})", text)
    if iso:
        return dt.date(int(iso.group(1)), int(iso.group(2)), int(iso.group(3)))
    m = re.search(r"(\d{1,2})(?:st|nd|rd|th)?\s+([A-Za-z]+)\s+(\d{4})", text)
    if not m or m.group(2).lower() not in MONTHS:
        raise ValueError(f"can't read a date in {text!r}")
    return dt.date(int(m.group(3)), MONTHS[m.group(2).lower()], int(m.group(1)))


def parse_deadline(text):
    """'9th January 2027, 11:59 PM' -> ISO datetime in IST."""
    day = parse_day(text)
    m = re.search(r"(\d{1,2}):(\d{2})\s*([AP]M)", text, re.I)
    hour, minute = (23, 59) if not m else (int(m.group(1)) % 12 + (12 if m.group(3).upper() == "PM" else 0), int(m.group(2)))
    return dt.datetime(day.year, day.month, day.day, hour, minute, tzinfo=IST).isoformat()


def parse_rounds(lines):
    text = "\n".join(lines)
    found = {}

    # "Important Dates" table: one row per intake.
    row = re.compile(r"^(\w+) Intake\n(\d{1,2}(?:st|nd|rd|th)? \w+ \d{4},? \d{1,2}:\d{2} [AP]M)\n(\d{1,2}(?:st|nd|rd|th)? \w+ \d{4})\n₹", re.M)
    for m in row.finditer(text):
        apply_by = parse_deadline(m.group(2))
        found[(m.group(1), apply_by[:4])] = {
            "name": m.group(1),
            "applyBy": apply_by,
            "nset": parse_day(m.group(3)).isoformat(),
        }

    # Featured intake: also has result, interview and final-offer dates.
    block = re.search(
        r"^(\w+) Intake Dates\n.*?Last Date to Apply\n(.+?)\nNSET Date\n(.+?)\n"
        r"NSET Result\n(.+?)\nDate of Interview\n(.+?)\nFinal Offer\n(.+?)$",
        text, re.M | re.S)
    if block:
        apply_by = parse_deadline(block.group(2))
        entry = found.setdefault((block.group(1), apply_by[:4]), {"name": block.group(1)})
        entry.update({
            "applyBy": apply_by,
            "nset": parse_day(block.group(3)).isoformat(),
            "result": parse_day(block.group(4)).isoformat(),
            "interviewsFrom": parse_day(block.group(5)).isoformat(),
            "finalOffer": parse_day(block.group(6)).isoformat(),
        })
    return found


def summary(lines):
    text = "\n".join(lines)
    print(text)
    path = os.environ.get("GITHUB_STEP_SUMMARY")
    if path:
        with open(path, "a", encoding="utf-8") as handle:
            handle.write(text + "\n")


def main():
    problems, notes = [], []
    pages = {}
    for url in (ADMISSION, FAQ):
        try:
            pages[url] = page_lines(url)
        except Exception as error:  # network or HTTP error
            problems.append(f"Couldn't load {url}: {error}")

    data = json.loads(ROUNDS_FILE.read_text(encoding="utf-8"))
    before = json.dumps(data, sort_keys=True)
    now = dt.datetime.now(IST)

    if ADMISSION in pages:
        lines = pages[ADMISSION]
        try:
            parsed = parse_rounds(lines)
        except ValueError as error:
            parsed = {}
            problems.append(f"Couldn't read the intake dates: {error}")
        if not parsed and any("Intake" in line for line in lines):
            problems.append("The admission page mentions an intake, but its dates couldn't be read. The page layout may have changed.")

        # Keep known rounds until 30 days after their deadline; the page wins on conflicts.
        rounds = {}
        for entry in data.get("rounds", []):
            if dt.datetime.fromisoformat(entry["applyBy"]) > now - dt.timedelta(days=30):
                rounds[(entry["name"], entry["applyBy"][:4])] = entry
        for key, entry in parsed.items():
            if key not in rounds:
                notes.append(f"New round found: {entry['name']}, apply by {entry['applyBy']}")
            rounds[key] = {**rounds.get(key, {}), **entry}
        data["rounds"] = sorted(rounds.values(), key=lambda r: r["applyBy"])

        start = re.search(r"Batch Commencement\s*:\s*([A-Za-z]+ \d{4})", "\n".join(lines))
        if start and start.group(1) != data.get("classesStart"):
            notes.append(f"Classes start changed to {start.group(1)}")
            data["classesStart"] = start.group(1)

    for url, needle, claim in WATCHED_FACTS:
        if url in pages and needle not in " ".join(pages[url]):
            problems.append(f"Check the site: \"{claim}\" may be out of date ({needle!r} is no longer on {url}).")

    # Refresh the "checked on" date when anything changed, or weekly.
    changed = json.dumps({k: v for k, v in data.items() if k != "checked"}, sort_keys=True) != \
        json.dumps({k: v for k, v in json.loads(before).items() if k != "checked"}, sort_keys=True)
    last = dt.date.fromisoformat(data.get("checked", "2000-01-01"))
    if not problems and (changed or (now.date() - last).days >= 7):
        data["checked"] = now.date().isoformat()

    if json.dumps(data, sort_keys=True) != before:
        ROUNDS_FILE.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        notes.append("rounds.json updated.")

    upcoming = [r for r in data.get("rounds", []) if dt.datetime.fromisoformat(r["applyBy"]) > now]
    notes.append("Upcoming rounds: " + (", ".join(f"{r['name']} (apply by {r['applyBy'][:10]})" for r in upcoming) or "none listed"))

    summary(["## SST official pages check", *[f"- {n}" for n in notes], *[f"- ⚠️ {p}" for p in problems]])
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())

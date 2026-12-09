"""Generate the English catalog, Chinese locale, and GitHub browse pages."""
import argparse
import csv
import json
import re
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
GALLERY = "https://seedance.astorie.ai/"
TOPIC_TRANSLATIONS = {
    "Action and adventure": "action",
    "Animation": "animation",
    "Comedy": "comedy",
    "Commercial": "commercial",
    "Documentary and travel": "documentary",
    "Drama": "drama",
    "Fantasy and sci-fi": "fantasy",
    "Food": "food",
    "Horror and suspense": "horror",
    "Lifestyle and UGC": "lifestyle",
    "Music and performance": "music",
    "Camera and VFX": "technique",
    "Other": "other",
}
UPPERCASE_WORDS = {
    "ai", "api", "asmr", "cd", "cgi", "crt", "dv", "fps", "fpv", "gta", "hud",
    "kpop", "led", "logo", "mv", "pov", "sfx", "ugc", "ui", "vfx", "vhs", "vr",
}
CATALOG_FIELDS = (
    "id", "title", "creator", "date", "category", "topic", "detail_verified",
)


def write_json(path, value):
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def english_title(url):
    slug = url.rstrip("/").rsplit("/", 1)[-1].rsplit("-", 1)[0]
    words = slug.split("-")
    title = " ".join(word.upper() if word in UPPERCASE_WORDS else word.capitalize() for word in words)
    return title.replace("Seedance 2 5", "Seedance 2.5").replace("Seedance 2 0", "Seedance 2.0")


def public_case(row, prefix):
    if re.fullmatch(rf"{prefix}-[0-9]+", row["id"]):
        identifier = row["id"]
    else:
        source_number = row["id"].split(":", 1)[-1]
        if not re.fullmatch(r"[0-9]+", source_number):
            raise ValueError(f"Invalid source case ID: {row['id']}")
        identifier = f"{prefix}-{source_number}"
    return {**{key: row[key] for key in CATALOG_FIELDS if key in row}, "id": identifier}


def clean_cell(value):
    return str(value).replace("&", "&amp;").replace("|", "&#124;").replace("[", r"\[").replace("]", r"\]").replace("<", "&lt;").replace(">", "&gt;").replace("\n", " ")


def localized_cases(cases, localized):
    return [{**entry, **localized.get(entry["id"], {})} for entry in cases]


def write_case_pages(entries, historical, config):
    for offset in range(0, len(entries), 100):
        page = offset // 100 + 1
        path = config["directory"] / f"{page:02}.md"
        files = (len(entries) + 99) // 100
        links = " · ".join(f"[{number:02}]({number:02}.md)" for number in range(1, files + 1))
        heading = config["strings"]["casePagesTitle"].format(start=offset + 1, end=min(offset + 100, len(entries)))
        lines = [f"# {heading}", "", links, "", config["strings"]["caseTable"], "| --- | --- | --- | --- |"]
        for row in entries[offset:offset + 100]:
            fragment = row["id"].replace("case-", "astorie-", 1)
            case_link = f'{GALLERY}{config["query"]}#{fragment}'
            lines.append(f'| {row["date"]} | [{clean_cell(row["title"])}]({case_link}) | '
                         f'{clean_cell(row["creator"])} | {clean_cell(row["category"])} |')
        path.write_text("\n".join(lines) + "\n", encoding="utf-8")

    lines = [f'# {config["strings"]["historicalTitle"]}', "", config["strings"]["historicalIntro"], "",
             config["strings"]["historicalTable"], "| --- | --- | --- | --- |"]
    for row in historical:
        case_link = f'{GALLERY}{config["query"]}#{row["id"]}'
        lines.append(f'| {row["date"]} | [{clean_cell(row["title"])}]({case_link}) | '
                     f'{clean_cell(row["creator"])} | {clean_cell(row["category"])} |')
    (config["directory"] / "historical.md").write_text("\n".join(lines) + "\n", encoding="utf-8")


def write_readme(config, cases, historical):
    strings = config["strings"]
    locale_links = config["localeLinks"]
    counts = Counter(row["category"] for row in cases)
    summary = strings["repoSummary"].format(cases=len(cases), history=len(historical))
    lines = [
        "# Awesome Seedance 2.5 Prompts", "", locale_links, "", summary, "",
        f'[{strings["browseGallery"]}]({GALLERY}{config["query"]}) · [CSV](catalog.csv) · [JSON](catalog.json)'
        f' · [{strings["historicalTitle"]}]({config["relativeDirectory"]}/historical.md)', "",
        f'{strings["dateRange"]} **{cases[-1]["date"]} – {cases[0]["date"]}**', "",
        f'## {strings["browseCases"]}', "",
        " · ".join(f"[{n:02}]({config['relativeDirectory']}/{n:02}.md)" for n in range(1, (len(cases) + 99) // 100 + 1)),
        "", f'## {strings["topicsHeading"]}', "", strings["topicsTable"], "| --- | ---: |",
        *[f"| {clean_cell(label)} | {count} |" for label, count in counts.most_common()], "",
        strings["mediaProvenance"], "",
    ]
    config["readme"].write_text("\n".join(lines), encoding="utf-8")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path, help="Source catalog snapshot with existing Chinese titles")
    args = parser.parse_args()
    catalog = json.loads(args.source.read_text())
    english = json.loads((ROOT / "locales/en.json").read_text())
    chinese_path = ROOT / "locales/zh-CN.json"
    chinese = json.loads(chinese_path.read_text())
    chinese_name = chinese["languageName"]
    existing_locale = chinese.get("cases", {})
    entries = []
    localized = {}
    for row in catalog["cases"]:
        entry = public_case(row, "case")
        topic = TOPIC_TRANSLATIONS[row["category"].split(" / ", 1)[-1]]
        if " / " in row["category"]:
            entry["category"] = row["category"].split(" / ", 1)[1]
            entry["title"] = english_title(row["source_url"])
            chinese_title = row["title"]
        else:
            translation = existing_locale.get(row["id"]) or existing_locale[entry["id"]]
            chinese_title = translation["title"]
        entry["topic"] = topic
        localized[entry["id"]] = {"title": chinese_title, "category": chinese["topics"][topic]}
        entries.append(entry)
    historical = [public_case(row, "archive") for row in catalog["historical_references"]]
    if len(entries) != len(localized) or len(historical) != len({row["id"] for row in historical}):
        raise ValueError("Duplicate case IDs in the source catalog")
    catalog = {
        "snapshot_date": catalog["snapshot_date"],
        "counts": {
            "cases": len(entries),
            "detail_pages_verified": sum(entry.get("detail_verified", False) for entry in entries),
            "historical_references": len(historical),
        },
        "cases": entries,
        "historical_references": historical,
    }
    chinese["cases"] = localized
    write_json(chinese_path, chinese)
    write_json(ROOT / "catalog.json", catalog)
    with (ROOT / "catalog.csv").open("w", encoding="utf-8", newline="") as output:
        writer = csv.DictWriter(output, CATALOG_FIELDS, extrasaction="ignore", lineterminator="\n")
        writer.writeheader()
        writer.writerows(entries)

    for locale, config in (
        (english, {"directory": ROOT / "cases", "relativeDirectory": "cases", "query": "",
                   "readme": ROOT / "README.md", "localeLinks": f"**English** · [{chinese_name}](README.zh-CN.md)"}),
        (chinese, {"directory": ROOT / "cases/zh-CN", "relativeDirectory": "cases/zh-CN",
                   "query": "?lang=zh-CN", "readme": ROOT / "README.zh-CN.md",
                   "localeLinks": f"[English](README.md) · **{chinese_name}**"}),
    ):
        config["strings"] = locale["strings"]
        rows = localized_cases(entries, locale.get("cases", {}))
        write_case_pages(rows, historical, config)
        write_readme(config, rows, historical)


if __name__ == "__main__":
    main()

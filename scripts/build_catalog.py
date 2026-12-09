"""Generate the English catalog, Chinese locale, and GitHub browse pages."""
import argparse
import csv
import json
import re
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
GALLERY = "https://astorie-ai.github.io/awesome-seedance-2.5-prompts/"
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
BASE_TOPICS = {
    "short-film": "Short film",
    "cinematic-showcase": "Cinematic showcase",
    "vlog": "Vlog and lifestyle",
    "commercial": "Brand and product advertising",
    "game-trailer": "Game trailers and promotional videos",
    "tutorial": "Explainers and tutorials",
    "music-video": "Music videos",
    "ugc": "UGC and talking-head advertising",
    "channel-assets": "Channel intros and branding assets",
}
CATALOG_FIELDS = (
    "id", "title", "source", "source_url", "original_url", "creator", "date", "category",
    "source_category", "model_evidence", "title_source", "detail_verified",
)


def write_json(path, value):
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def english_title(url):
    slug = url.rstrip("/").rsplit("/", 1)[-1].rsplit("-", 1)[0]
    words = slug.split("-")
    title = " ".join(word.upper() if word in UPPERCASE_WORDS else word.capitalize() for word in words)
    return title.replace("Seedance 2 5", "Seedance 2.5").replace("Seedance 2 0", "Seedance 2.0")


def normalize_source_category(label, locale_map):
    return locale_map.get(label, label)


def clean_cell(value):
    return str(value).replace("&", "&amp;").replace("|", "&#124;").replace("[", r"\[").replace("]", r"\]").replace("<", "&lt;").replace(">", "&gt;").replace("\n", " ")


def localized_cases(cases, localized):
    return [{**entry, **localized.get(entry["id"], {})} for entry in cases]


def write_case_pages(entries, historical, config):
    for offset in range(0, len(entries), 100):
        page = offset // 100 + 1
        path = config["directory"] / f"{page:02}.md"
        files = len(entries) // 100
        links = " · ".join(f"[{number:02}]({number:02}.md)" for number in range(1, files + 1))
        heading = config["strings"]["casePagesTitle"].format(start=offset + 1, end=offset + 100)
        lines = [f"# {heading}", "", links, "", config["strings"]["caseTable"], "| --- | --- | --- | --- | --- |"]
        for row in entries[offset:offset + 100]:
            case_link = f'{GALLERY}{config["query"]}#{row["id"]}'
            lines.append(f'| {row["date"]} | [{clean_cell(row["title"])}]({case_link}) | '
                         f'{clean_cell(row["creator"])} | {clean_cell(row["category"])} | '
                         f'[{config["strings"]["sourceLink"]}]({row["source_url"]}) |')
        path.write_text("\n".join(lines) + "\n", encoding="utf-8")

    lines = [f'# {config["strings"]["historicalTitle"]}', "", config["strings"]["historicalIntro"], "",
             config["strings"]["historicalTable"], "| --- | --- | --- | --- | --- |"]
    for row in historical:
        source = f'[{row["source"]}]({row["source_url"]})'
        creator = f'[{clean_cell(row["creator"])}]({row["original_url"]})'
        case_link = f'{GALLERY}{config["query"]}#{row["id"]}'
        lines.append(f'| {row["date"]} | [{clean_cell(row["title"])}]({case_link}) | {creator} | '
                     f'{clean_cell(row["category"])} | {source} |')
    (config["directory"] / "historical.md").write_text("\n".join(lines) + "\n", encoding="utf-8")


def write_readme(config, cases, historical, catalog):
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
        " · ".join(f"[{n:02}]({config['relativeDirectory']}/{n:02}.md)" for n in range(1, len(cases) // 100 + 1)),
        "", f'## {strings["topicsHeading"]}', "", strings["topicsTable"], "| --- | ---: |",
        *[f"| {clean_cell(label)} | {count} |" for label, count in counts.most_common()], "",
        strings["titleProvenance"], "", strings["mediaProvenance"], "",
        f'## {strings["sourcesHeading"]}', "",
        "- [YouMind Seedance 2.5](https://youmind.com/zh-CN/seedance-2-5-prompts)",
        "- [EvoLink Seedance collection](https://github.com/Evolink-AI/awesome-seedance-2.5-prompts)",
        "- [Astorie Seedance 2.0](https://github.com/astorie-ai/awesome-seedance-2-prompt)",
        "- [Martini Art Seedance 2.0](https://github.com/MartiniArt/awesome-seedance-2-prompt)",
        "", strings["historicalCounts"].format(**catalog["counts"]["historical_references"]), "",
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
    source_category_map = {label: BASE_TOPICS[key] for key, label in chinese["sourceCategories"].items()}
    entries = catalog["cases"]
    historical = catalog["historical_references"]
    localized = {}
    for row in entries:
        english_topic = row["category"].split(" / ", 1)[1]
        topic = TOPIC_TRANSLATIONS[english_topic]
        localized[row["id"]] = {"title": row["title"], "category": chinese["topics"][topic]}
        row["title"] = english_title(row["source_url"])
        row["title_source"] = "url_slug"
        row["category"] = english_topic
        row["topic"] = topic
        row["source_category"] = normalize_source_category(row["source_category"], source_category_map)
        row["source_categories"] = [normalize_source_category(label, source_category_map)
                                    for label in row["source_categories"]]
    assert len(entries) == len(localized) == 1000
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
        write_readme(config, rows, historical, catalog)


if __name__ == "__main__":
    main()

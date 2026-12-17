import json
import re
from pathlib import Path
from urllib.parse import urlparse

INPUT_FILE = Path("nva-publications.json")
OUTPUT_DIR = Path("_publications")

TARGET_YEAR = "2026"
TARGET_PERSON_ID = "https://api.nva.unit.no/cristin/person/477737"
TARGET_PERSON_NAME = "Natalia Mitrofanova"


def slugify(text):
    """Create a filesystem- and URL-friendly slug."""
    text = text.lower()
    text = re.sub(r"[^a-z0-9]+", "-", text)
    return text.strip("-")[:90]


def yaml_quote(value):
    """Quote a simple YAML string safely."""
    if value is None:
        return '""'

    value = str(value).replace("\\", "\\\\").replace('"', '\\"')
    value = value.replace("\n", " ")
    return f'"{value}"'


def get_people(record):
    """Return authors and editors from an NVA record."""
    people = []

    for field in ("author", "editor"):
        value = record.get(field, [])

        if isinstance(value, dict):
            value = [value]

        if isinstance(value, list):
            people.extend(value)

    return people


def is_target_publication(record):
    """Keep 2026 records involving Natalia Mitrofanova."""
    if str(record.get("datePublished", "")) != TARGET_YEAR:
        return False

    for person in get_people(record):
        if not isinstance(person, dict):
            continue

        person_id = person.get("@id")
        person_name = person.get("name")

        if person_id == TARGET_PERSON_ID or person_name == TARGET_PERSON_NAME:
            return True

    return False


def get_authors(record):
    """Return a comma-separated list of authors or editors."""
    people = record.get("author") or record.get("editor") or []

    if isinstance(people, dict):
        people = [people]

    names = []
    for person in people:
        if isinstance(person, dict) and person.get("name"):
            names.append(person["name"])

    return ", ".join(names)


def get_category(record):
    """Map Schema.org types to Academic Pages categories."""
    record_type = record.get("@type", "")

    if isinstance(record_type, list):
        record_type = record_type[0] if record_type else ""

    if record_type == "Book":
        return "books"

    if record_type in {
        "PresentationDigitalDocument",
        "ConferenceProceedings",
        "ConferencePaper",
    }:
        return "conferences"

    # Chapters and scholarly articles go under Journal Articles
    return "manuscripts"


def get_venue(record):
    """Extract the most useful publication venue."""
    part_of = record.get("isPartOf", {})

    if not isinstance(part_of, dict):
        return ""

    # Journal article:
    # article -> issue -> volume -> periodical
    if part_of.get("@type") == "PublicationIssue":
        volume = part_of.get("isPartOf", {})
        if isinstance(volume, dict):
            periodical = volume.get("isPartOf", {})
            if isinstance(periodical, dict):
                return periodical.get("name", "")

    return part_of.get("name", "")


def get_pages(record):
    start = record.get("pageStart")
    end = record.get("pageEnd")

    if start and end:
        return f"{start}-{end}"
    if start:
        return str(start)

    return ""


def get_identifier(record):
    identifier = record.get("identifier", "")

    if isinstance(identifier, dict):
        return (
            identifier.get("value")
            or identifier.get("url")
            or identifier.get("@id")
            or ""
        )

    return str(identifier)


def get_filename(record):
    title = record.get("name", "untitled-publication")
    nva_url = record.get("url") or record.get("@id") or ""

    # The final part of the NVA URL is a stable identifier.
    nva_id = urlparse(nva_url).path.rstrip("/").split("/")[-1]

    title_slug = slugify(title)

    if nva_id:
        return f"{TARGET_YEAR}-{title_slug}-{nva_id[:12]}.md"

    return f"{TARGET_YEAR}-{title_slug}.md"


def build_markdown(record):
    title = record.get("name", "Untitled publication")
    nva_url = record.get("url") or record.get("@id") or ""
    publication_type = record.get("@type", "")
    authors = get_authors(record)
    category = get_category(record)
    venue = get_venue(record)
    pages = get_pages(record)
    identifier = get_identifier(record)
    abstract = record.get("abstract", "")

    # Use January 1 because the NVA export provides only a year.
    # This is only used for the filename and Jekyll date.
    date = f"{TARGET_YEAR}-01-01"

    permalink_slug = slugify(title)

    lines = [
        "---",
        f"title: {yaml_quote(title)}",
        "collection: publications",
        f"category: {yaml_quote(category)}",
        f"permalink: /publication/{permalink_slug}",
        f"date: {date}",
        f"authors: {yaml_quote(authors)}",
        f"venue: {yaml_quote(venue)}",
        f"publication_type: {yaml_quote(publication_type)}",
        f"paperurl: {yaml_quote(nva_url)}",
        f"nva_url: {yaml_quote(nva_url)}",
        f"nva_id: {yaml_quote(nva_url)}",
        f"identifier: {yaml_quote(identifier)}",
        f"pages: {yaml_quote(pages)}",
        "---",
        "",
    ]

    if abstract:
        lines.extend([
            "## Abstract",
            "",
            abstract,
            "",
        ])

    return "\n".join(lines)


def main():
    if not INPUT_FILE.exists():
        raise SystemExit(f"Could not find {INPUT_FILE}")

    with INPUT_FILE.open(encoding="utf-8") as file:
        data = json.load(file)

    records = data.get("itemListElement", [])

    if not isinstance(records, list):
        raise SystemExit("The JSON file does not contain an itemListElement list")

    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

    selected = [
        record
        for record in records
        if isinstance(record, dict) and is_target_publication(record)
    ]

    print(f"Found {len(selected)} matching 2026 publication(s).")

    for record in selected:
        filename = get_filename(record)
        output_file = OUTPUT_DIR / filename
        output_file.write_text(build_markdown(record), encoding="utf-8")
        print(f"Created {output_file}")


if __name__ == "__main__":
    main()

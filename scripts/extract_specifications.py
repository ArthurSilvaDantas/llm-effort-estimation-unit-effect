"""
Extract the 88 specifications from the raw files and save them to data/specifications/

Source: data/raw/calikli_alhamed_2025_batches/
Output: data/specifications/<id>.txt

Each raw file contains the full prompt of the original study (Çalıklı & Alhamed, 2025),
which includes the project description + 8 user stories. This script extracts only
that part, discarding the original study's experimental instructions.

Usage:
    python scripts/extract_specifications.py           # extract everything
    python scripts/extract_specifications.py --force   # re-extract even if files exist
"""

import re
import sys
import argparse
from pathlib import Path

ROOT       = Path(__file__).parent.parent
SOURCE_DIR = ROOT / "data" / "raw" / "calikli_alhamed_2025_batches"
DEST_DIR   = ROOT / "data" / "specifications"

PROJECT_PREFIX = {
    "Spring XD":          "spring-xd",
    "Hyperledger Fabric": "hyperledger",
    "Mule":               "mule",
}


def extract_spec_text(content: str) -> str | None:
    """
    Extract the project description + user stories from a batch file.
    The relevant content follows 'Requirements of the application ... are as follows:'.
    """
    match = re.search(
        r"'role': 'user', 'content': '(.*?)'\}]",
        content,
        re.DOTALL,
    )
    if not match:
        return None

    prompt_text = match.group(1)
    prompt_text = (
        prompt_text
        .replace("\\n", "\n")
        .replace("\\'", "'")
        .replace('\\"', '"')
    )

    spec_match = re.search(
        r"Requirements of the application .+? are as follows:\n(.+)",
        prompt_text,
        re.DOTALL,
    )
    if not spec_match:
        return None

    return spec_match.group(1).strip()


def main():
    parser = argparse.ArgumentParser(
        description="Extract specifications from the raw files into data/specifications/"
    )
    parser.add_argument(
        "--force", action="store_true",
        help="Re-extract even if the destination file already exists"
    )
    args = parser.parse_args()

    if not SOURCE_DIR.exists():
        print(f"Source directory not found: {SOURCE_DIR}")
        print("Make sure data/raw/calikli_alhamed_2025_batches/ exists.")
        sys.exit(1)

    DEST_DIR.mkdir(parents=True, exist_ok=True)

    batch_files = sorted(SOURCE_DIR.glob("*.txt"))
    print(f"{len(batch_files)} raw files found in {SOURCE_DIR.name}/")

    saved = skipped = errors = 0

    for batch_file in batch_files:
        stem = batch_file.stem  # e.g., "Spring XD_batch_3"

        project = next(
            (p for p in PROJECT_PREFIX if stem.startswith(p)), None
        )
        if not project:
            print(f"  SKIP (unknown project): {stem}")
            continue

        num_match = re.search(r"_batch_(\d+)$", stem)
        if not num_match:
            print(f"  SKIP (no batch number): {stem}")
            continue

        batch_num = int(num_match.group(1))
        spec_id   = f"{PROJECT_PREFIX[project]}-{batch_num:03d}"
        dest_file = DEST_DIR / f"{spec_id}.txt"

        if dest_file.exists() and not args.force:
            skipped += 1
            continue

        content   = batch_file.read_text(encoding="utf-8", errors="replace")
        spec_text = extract_spec_text(content)

        if not spec_text:
            print(f"  ERR (extraction failed): {stem}")
            errors += 1
            continue

        dest_file.write_text(spec_text, encoding="utf-8")
        saved += 1
        print(f"  OK  {spec_id}")

    print()
    print(f"Result: {saved} extracted, {skipped} already existed, {errors} errors")
    print(f"Specifications in: {DEST_DIR}")


if __name__ == "__main__":
    main()

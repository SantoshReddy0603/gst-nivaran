"""Record the model's real reading of each sample notice, so the samples show model provenance without a live call.

Needs ADAPTION_API_KEY (api/.env). Run from the api folder:  python samples/build_extract_cache.py
"""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app import extract, llm  # noqa: E402
from app.main import SAMPLE_LIST  # noqa: E402

SAMPLES = Path(__file__).resolve().parent


def main() -> None:
    if not llm.enabled():
        sys.exit("ADAPTION_API_KEY is not set")
    cache: dict = {}
    for s in SAMPLE_LIST:
        text = extract.pdf_text((SAMPLES / s["id"] / "notice.pdf").read_bytes())
        got = None
        for _ in range(2):  # one retry on a bad or empty answer
            got = extract._llm_extract(text, timeout=40, form=extract.extract_rules(text).form)
            if got:
                break
        if got:
            cache[s["id"]] = {"model": got[1], "fields": got[0].model_dump(by_alias=True, exclude={"raw_text"})}
        print(s["id"], "model" if got else "skipped", flush=True)
    extract.SAMPLE_CACHE.write_text(json.dumps(cache, ensure_ascii=False, indent=1), encoding="utf-8")


if __name__ == "__main__":
    main()

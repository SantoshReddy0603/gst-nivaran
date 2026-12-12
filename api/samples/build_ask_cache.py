"""Pre-generate English answers to the three suggested questions for each sample notice.

Needs ADAPTION_API_KEY (api/.env). Run from the api folder:  python samples/build_ask_cache.py
"""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app import extract, llm  # noqa: E402
from app.ask import CACHE_FILE, SUGGESTED, _model_answer  # noqa: E402

SAMPLES = Path(__file__).resolve().parent


def main() -> None:
    if not llm.enabled():
        sys.exit("ADAPTION_API_KEY is not set")
    cache: dict = json.loads(CACHE_FILE.read_text(encoding="utf-8")) if CACHE_FILE.exists() else {}
    for sid in ("asmt10-itc", "drc01a-itc", "reg17-nonfiling", "drc01-scn", "drc01c-itc", "drc01b-outward"):
        n = extract.extract_from_text(extract.pdf_text((SAMPLES / sid / "notice.pdf").read_bytes()),
                                      use_model=False)
        entry = cache.setdefault(f"{n.form}|{n.reference_no}", {})
        for q in SUGGESTED:
            if q.lower() in entry:  # keep answers already generated
                continue
            answer = _model_answer(n, q, "en") or _model_answer(n, q, "en")
            if answer:
                entry[q.lower()] = {"en": {"answer": answer, "model": llm.text_model()}}
            print(sid, q, "model" if answer else "skipped", flush=True)
    CACHE_FILE.parent.mkdir(exist_ok=True)
    CACHE_FILE.write_text(json.dumps(cache, ensure_ascii=False, indent=1), encoding="utf-8")


if __name__ == "__main__":
    main()

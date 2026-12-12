"""Pre-generate sample explanations in all languages with the live model.

Needs ADAPTION_API_KEY (api/.env). Run from the api folder:  python samples/build_cache.py
"""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app import extract, llm  # noqa: E402
from app.explain import CACHE_FILE, LANG_NAME, _llm_rewrite, template_en, template_hi  # noqa: E402

SAMPLES = Path(__file__).resolve().parent


def main() -> None:
    if not llm.enabled():
        sys.exit("ADAPTION_API_KEY is not set")
    cache: dict = json.loads(CACHE_FILE.read_text(encoding="utf-8")) if CACHE_FILE.exists() else {}
    for sid in ("asmt10-itc", "drc01a-itc", "reg17-nonfiling", "drc01-scn", "drc01c-itc", "drc01b-outward"):
        n = extract.extract_from_text(extract.pdf_text((SAMPLES / sid / "notice.pdf").read_bytes()),
                                      use_model=False)
        entry = cache.setdefault(f"{n.form}|{n.reference_no}", {})
        for lang in LANG_NAME:
            if lang in entry:  # keep text already generated
                continue
            base = template_hi(n) if lang == "hi" else template_en(n)
            texts = None
            for _ in range(2):  # one retry on a bad or empty answer
                texts = _llm_rewrite(n, base, lang)
                if texts:
                    break
            entry[lang] = (texts or base).model_dump()
            print(sid, lang, "model" if texts else "template", flush=True)
    CACHE_FILE.parent.mkdir(exist_ok=True)
    CACHE_FILE.write_text(json.dumps(cache, ensure_ascii=False, indent=1), encoding="utf-8")


if __name__ == "__main__":
    main()

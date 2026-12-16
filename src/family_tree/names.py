"""Name normalisation for matching: Polish diacritics, Russian Cyrillic -> Polish transliteration,
given-name equivalents (Иосиф = Józef) and Russified surname endings (-ский = -ski)."""

from __future__ import annotations

import re
import tomllib
import unicodedata
from functools import lru_cache
from importlib import resources

# Russian -> Polish transliteration (Polish orthography, as Polish genealogists write it)
_RU_PL = {
    "а": "a", "б": "b", "в": "w", "г": "g", "д": "d", "е": "e", "ё": "io", "ж": "ż", "з": "z",
    "и": "i", "й": "j", "к": "k", "л": "ł", "м": "m", "н": "n", "о": "o", "п": "p", "р": "r",
    "с": "s", "т": "t", "у": "u", "ф": "f", "х": "ch", "ц": "c", "ч": "cz", "ш": "sz", "щ": "szcz",
    "ъ": "", "ы": "y", "ь": "", "э": "e", "ю": "ju", "я": "ja",
    # pre-1918 orthography
    "і": "i", "ѣ": "e", "ѳ": "f", "ѵ": "i",
}
_SOFTENING = set("ьеёиюяі")


@lru_cache(maxsize=1)
def terms() -> dict:
    data = resources.files("family_tree").joinpath("ru_pl_terms.toml").read_text(encoding="utf-8")
    return tomllib.loads(data)


def is_cyrillic(s: str) -> bool:
    return any("Ѐ" <= ch <= "ӿ" for ch in s)


def transliterate(s: str) -> str:
    out = []
    low = s.lower()
    for i, ch in enumerate(low):
        nxt = low[i + 1] if i + 1 < len(low) else ""
        if ch == "л" and nxt in _SOFTENING:
            t = "l"
        elif ch in "еяю" and (i == 0 or not low[i - 1].isalpha() or low[i - 1] in "аеиоуыэюяьъ"):
            t = {"е": "je", "я": "ja", "ю": "ju"}[ch]
        elif ch in "яю" and i > 0 and low[i - 1] in "бвгдзкмнпрстфхл":
            t = {"я": "ia", "ю": "iu"}[ch]
        else:
            t = _RU_PL.get(ch, ch)
        if s[i].isupper() and t:
            t = t[0].upper() + t[1:]
        out.append(t)
    return "".join(out)


def fold(s: str) -> str:
    """Lower-case ASCII key: strip diacritics, ł->l, collapse spaces/hyphens."""
    s = s.replace("ł", "l").replace("Ł", "L")
    s = unicodedata.normalize("NFKD", s)
    s = "".join(ch for ch in s if not unicodedata.combining(ch))
    return re.sub(r"[\s\-]+", " ", s.lower()).strip()


def _phonetic(s: str) -> str:
    """Fold Polish spellings to how they come out of Russian transcription and back:
    ą/ę -> on/en (om/em before b, p), ó -> u, and drop the softening i in zie/sie/cie/nie/dzie
    (Zieliński = Зелинский -> zelinski, Wójcik = Вуйцик -> wujcik, Wąchock = Вонхоцк -> wonchock)."""
    s = s.lower()
    s = re.sub(r"ą(?=[bp])", "om", s)
    s = re.sub(r"ę(?=[bp])", "em", s)
    s = s.replace("ą", "on").replace("ę", "en").replace("ó", "u")
    k = fold(s)
    k = k.replace("y", "i")
    return re.sub(r"(?<=[zscndl])i(?=[aeou])", "", k)


def given_key(name: str) -> str:
    """Key for the first given name; Russian forms map to their Polish equivalent."""
    first = (name or "").strip().split(" ")[0] if name else ""
    if not first:
        return ""
    if is_cyrillic(first):
        pl = terms()["given_names"].get(first.lower().replace("ё", "е"))
        first = pl or transliterate(first)
    return fold(first)


def surname_key(name: str) -> str:
    s = (name or "").strip()
    if not s:
        return ""
    if is_cyrillic(s):
        s = transliterate(s)
    k = _phonetic(s)
    for end, repl in sorted(terms()["surname_endings"].items(), key=lambda kv: -len(kv[0])):
        if k.endswith(end):
            k = k[: -len(end)] + repl
            break
    # feminine/masculine pairs compare equal: Kowalska ~ Kowalski, Nowakowa ~ Nowak
    k = re.sub(r"(sk|ck|dzk)a$", r"\1i", k)
    k = re.sub(r"(owa|owna|ówna|anka)$", "", k) if len(k) > 6 else k
    return k


def same_given(a: str, b: str) -> bool:
    ka, kb = given_key(a), given_key(b)
    return bool(ka) and ka == kb


def same_surname(a: str, b: str) -> bool:
    ka, kb = surname_key(a), surname_key(b)
    return bool(ka) and ka == kb


def place_key(p: str) -> str:
    """First component of a place ('Wąchock, pow. iłżecki' -> 'wachock'), transliterated if Cyrillic."""
    first = (p or "").split(",")[0].strip()
    if is_cyrillic(first):
        first = transliterate(first)
    k = _phonetic(first)
    # Russian locative/genitive forms: 'w Wąchocku'/'Вонхоцке' are left to the model; strip 'w '/'we '
    return re.sub(r"^(w|we|в|во) ", "", k)

"""Turns English, Hindi and Hinglish text into one shared set of search terms."""

import re
import unicodedata

_WORD = re.compile(r"[a-z]+|[0-9]+|[\u0900-\u0963\u0971-\u097f]+")
_ORDINAL = re.compile(r"\b(\d{1,2})\s*(?:th|vi|vin|veen|वीं|वी|वें|वां)(?![a-z\u0900-\u097f])")
_DEVANAGARI_DIGITS = {0x0966 + digit: str(digit) for digit in range(10)}

_CONSONANTS = dict(
    zip(
        "कखगघङचछजझञटठडढणतथदधनपफबभमयरलवशषसह",
        "k kh g gh n ch chh j jh n t th d dh n t th d dh n p ph b bh m y r l v sh sh s h".split(),
        strict=True,
    )
)
_VOWELS = dict(zip("अआइईउऊएऐओऔऋऑ", "a a i i u u e ai o au ri o".split(), strict=True))
_VOWEL_SIGNS = dict(zip("ािीुूेैोौृॉ", "a i i u u e ai o au ri o".split(), strict=True))
_NASALS = "ंँ"
_VIRAMA = "्"

STOPWORDS = frozenset(
    "a an the for of in on at to and or by with from is are how what where which who when i my me "
    "ka ke ki ko se me mein men par liye hai hain aur kya kaise kab ek ya wala wale "
    "job recruitment apply online form latest new sarkari official".split()
)

_EQUIVALENTS = {
    "job": "jobs naukri naukari nokri rojgar rozgar vacancy vacancies",
    "recruitment": "recruitments bharti bharati bhartee bharatiyan",
    "result": "results rijalt parinam natija natije",
    "exam": "exams examination examinations pariksha parikshaen",
    "admit": "edmit pravesh hall",
    "card": "cards kard patr ticket",
    "answer": "answers uttar ansar",
    "key": "keys kunji ki",
    "syllabus": "silebas silabas pathyakram",
    "admission": "admissions edmishan dakhila",
    "teacher": "teachers teaching shikshak shikshika tichar adhyapak",
    "railway": "railways relve relave rel rail",
    "police": "pulis",
    "bank": "banks banking baink bainking",
    "constable": "constables kanstebal sipahi",
    "army": "sena",
    "nurse": "nurses nursing nars narsing",
    "engineer": "engineers engineering injiniyar abhiyanta",
    "clerk": "clerks klark lipik",
    "salary": "vetan tankhwah selari pay",
    "age": "umr aayu ayu umar",
    "eligibility": "eligible yogyata patrata",
    "qualification": "qualifications education shaikshik",
    "photo": "photos photograph foto",
    "government": "govt gov sarkar",
    "sarkari": "sarakari",
    "private": "praivet nijee",
    "document": "documents dastavez dastavej kagaj",
    "form": "forms farm avedan application",
    "graduate": "graduates graduation snatak degree",
    "fee": "fees shulk",
    "remote": "wfh ghar",
    "fresher": "freshers",
    "pass": "paas pas",
    "company": "companies kampani",
    "woman": "women mahila female",
    "preparation": "prepare preparing taiyari tayari",
    "10th": "matric matriculation dasvin dasvi highschool",
    "12th": "intermediate inter barahvin barahvi",
    "doctor": "daktar chikitsak",
    "resume": "cv biodata",
    "fake": "fraud scam farji thagi",
}
_PHRASES = {
    "work from home": "remote",
    "sub inspector": "si",
    "staff selection commission": "ssc",
    "post office": "indiapost",
    "india post": "indiapost",
}
_UNINFLECTED_ENDINGS = ("ss", "us", "is")
_PLURAL_MIN_LENGTH = 5
_CANONICAL = {alias: term for term, aliases in _EQUIVALENTS.items() for alias in aliases.split()}

ASSOCIATIONS: dict[str, tuple[str, ...]] = {
    "railway": ("rrb", "rrc", "ntpc"),
    "rrb": ("railway",),
    "bank": ("ibps", "sbi", "rbi"),
    "teacher": ("tgt", "pgt", "prt", "ctet", "tet"),
    "defence": ("army", "navy", "agniveer"),
    "army": ("agniveer", "defence"),
    "police": ("constable", "si"),
    "engineer": ("je", "ae"),
    "nurse": ("anm", "gnm"),
    "clerk": ("ldc", "udc"),
    "doctor": ("mbbs", "surgeon", "medical"),
    "fresher": ("intern", "internship", "trainee"),
    "ias": ("upsc", "civil"),
    "ssc": ("cgl", "chsl", "mts"),
}


def tokenize(text: str) -> list[str]:
    folded = unicodedata.normalize("NFC", text).translate(_DEVANAGARI_DIGITS).lower()
    for phrase, term in _PHRASES.items():
        folded = folded.replace(phrase, term)
    ordinals = [f"{number}th" for number in _ORDINAL.findall(folded)]
    words = (_canonical(word) for word in _WORD.findall(_ORDINAL.sub(" ", folded)))
    return ordinals + [word for word in words if word]


def query_terms(query: str) -> list[str]:
    """Meaningful terms of a query. Falls back to every term when all of them are common words."""
    terms = list(dict.fromkeys(tokenize(query)))
    return [term for term in terms if term not in STOPWORDS] or terms


def romanize(word: str) -> str:
    """Spells a Devanagari word the way people usually type it in Latin letters."""
    decomposed = unicodedata.normalize("NFD", word).replace("\u093c", "")
    output: list[str] = []
    has_inherent_vowel = False
    for char in decomposed:
        if char in _CONSONANTS:
            output.append(("a" if has_inherent_vowel else "") + _CONSONANTS[char])
            has_inherent_vowel = True
            continue
        if has_inherent_vowel and char in _NASALS:
            output.append("a")
        output.append(_VOWELS.get(char) or _VOWEL_SIGNS.get(char) or ("n" if char in _NASALS else ""))
        has_inherent_vowel = False
    return "".join(output)


def _canonical(word: str) -> str:
    latin = romanize(word) if word[0] >= "\u0900" else word
    return _CANONICAL.get(latin) or _CANONICAL.get(_singular(latin), _singular(latin))


def _singular(word: str) -> str:
    is_plural = len(word) >= _PLURAL_MIN_LENGTH and word.endswith("s")
    return word[:-1] if is_plural and not word.endswith(_UNINFLECTED_ENDINGS) else word

"""Нормализация текста, извлечённого из CV/вакансий.

Задача: привести текст к виду, в котором его можно честно сравнивать с
требованиями вакансии, и одновременно ЗАПОМНИТЬ, что пришлось чинить —
потому что всё, что мы чиним здесь, ATS у работодателя, скорее всего, НЕ чинит.
"""
import re
import unicodedata

# Кириллические буквы, визуально неотличимые от латинских.
HOMOGLYPHS = {
    'А': 'A', 'В': 'B', 'Е': 'E', 'К': 'K', 'М': 'M', 'Н': 'H', 'О': 'O',
    'Р': 'P', 'С': 'C', 'Т': 'T', 'У': 'Y', 'Х': 'X', 'І': 'I', 'Ј': 'J',
    'а': 'a', 'е': 'e', 'о': 'o', 'р': 'p', 'с': 'c', 'у': 'y', 'х': 'x',
    'і': 'i', 'ј': 'j', 'ѕ': 's',
}
CYRILLIC = re.compile(r'[Ѐ-ӿ]')
LATIN = re.compile(r'[A-Za-z]')

# Символы, которые ломают точное совпадение ключевых слов.
CHAR_FIXES = {
    '‐': '-', '‑': '-', '‒': '-', '–': '-', '—': '-',
    '―': '-', '−': '-', '­': '',
    ' ': ' ', ' ': ' ', ' ': ' ', ' ': ' ', '​': '',
    '│': '|', '┃': '|', '｜': '|',
    '‘': "'", '’': "'", '“': '"', '”': '"',
    '…': '...',
}

EMAIL_TAIL = re.compile(r'[\w.+-]+@[\w.-]*$')
URL_TAIL = re.compile(r'(https?://|www\.)\S*$')


# Непрерывная цепочка букв. «API-тестування» — это две цепочки, «API» и «тестування»:
# подмена букв бывает только ВНУТРИ одной цепочки («QА» с кириллической А).
LETTERS = re.compile(r'[^\W\d_]+')


def _mixed(part):
    return bool(CYRILLIC.search(part) and LATIN.search(part))


def find_homoglyph_words(text):
    """Слова, где кириллица подмешана в латиницу (или наоборот) внутри одной цепочки букв."""
    out = []
    for word in re.findall(r'\S+', text):
        if any(_mixed(part) for part in LETTERS.findall(word)):
            out.append(word)
    return sorted(set(out))


def fix_homoglyphs(text):
    """Меняет кириллические двойники на латиницу — только в латинских по сути словах.

    Раньше чинилось всё слово целиком, и украинское «API-тестування» превращалось в
    «API-тecтyвaння»: ни один украинский или русский ключ после этого не находился.
    """
    def fix_part(m):
        part = m.group(0)
        if _mixed(part) and len(LATIN.findall(part)) >= len(CYRILLIC.findall(part)):
            return ''.join(HOMOGLYPHS.get(ch, ch) for ch in part)
        return part
    return LETTERS.sub(fix_part, text)


def find_odd_chars(text):
    found = {}
    for ch in text:
        if ch in CHAR_FIXES and ch not in (' ',):
            found[ch] = found.get(ch, 0) + 1
    return found


def find_broken_wraps(text):
    """Строки, где email/URL разорван переносом — типовая беда двухколоночных CV."""
    broken = []
    lines = text.split('\n')
    for i, line in enumerate(lines[:-1]):
        stripped = line.rstrip()
        nxt = lines[i + 1].lstrip()
        if not nxt:
            continue
        if EMAIL_TAIL.search(stripped) and not re.search(r'@[\w-]+\.[a-z]{2,}$', stripped, re.I):
            broken.append(('email', stripped[-45:], nxt[:25]))
        elif URL_TAIL.search(stripped) and stripped.endswith(('-', '/', '.')):
            broken.append(('url', stripped[-45:], nxt[:25]))
    return broken


# Продолжение разорванного адреса: одно «слово» из символов адреса, с маленькой буквы
# или цифры («example», «gmail.com»). Заголовок «Requirements», «* Cover letter» или
# «🔍 Кого шукаємо?» продолжением ссылки не бывают.
CONTINUATION = re.compile(r'^[a-z0-9][\w\-./?=&%#~@+]*$')


def repair_wraps(text):
    """Склеивает email/URL, разорванные переносом строки.

    Раньше склеивалось со следующей строкой всегда — даже через пустую строку. Любая
    строка после целой ссылки, оканчивающейся на «/», исчезала: так пропал первый
    вопрос анкеты «Cover letter» и заголовок «Кого шукаємо?» у вакансии с Djinni.
    """
    lines = text.split('\n')
    out = []
    join_next = False
    for line in lines:
        first = (line.strip().split(' ') or [''])[0]
        if join_next and out and first and CONTINUATION.match(first):
            out[-1] = out[-1].rstrip() + line.lstrip()
        else:
            out.append(line)
        tail = out[-1].rstrip()
        join_next = bool(
            (EMAIL_TAIL.search(tail) and not re.search(r'@[\w-]+\.[a-z]{2,}$', tail, re.I))
            or (URL_TAIL.search(tail) and tail.endswith(('-', '/')))
        )
    return '\n'.join(out)


def normalize(text):
    """Полная нормализация: то, что видит человек, приводим к машинному виду."""
    text = unicodedata.normalize('NFKC', text)
    for bad, good in CHAR_FIXES.items():
        text = text.replace(bad, good)
    text = fix_homoglyphs(text)
    text = repair_wraps(text)
    text = re.sub(r'[ \t]+', ' ', text)
    return text


def flat(text):
    """Одна строка в нижнем регистре — для поиска ключевых слов."""
    return re.sub(r'\s+', ' ', normalize(text).lower())

COUNTRIES = (
    {"code": "de", "name": "Германия", "qid": "Q183", "priority": 1, "order": 1},
    {"code": "gb", "name": "Великобритания", "qid": "Q145", "priority": 1, "order": 2},
    {"code": "no", "name": "Норвегия", "qid": "Q20", "priority": 1, "order": 3},
    {"code": "se", "name": "Швеция", "qid": "Q34", "priority": 1, "order": 4},
    {"code": "ch", "name": "Швейцария", "qid": "Q39", "priority": 1, "order": 5},
    {"code": "ie", "name": "Ирландия", "qid": "Q27", "priority": 1, "order": 6},
    {"code": "fi", "name": "Финляндия", "qid": "Q33", "priority": 1, "order": 7},
    {"code": "ee", "name": "Эстония", "qid": "Q191", "priority": 1, "order": 8},
    {"code": "fr", "name": "Франция", "qid": "Q142", "priority": 2, "order": 9},
    {"code": "lu", "name": "Люксембург", "qid": "Q32", "priority": 2, "order": 10},
    {"code": "lt", "name": "Литва", "qid": "Q37", "priority": 2, "order": 11},
    {"code": "es", "name": "Испания", "qid": "Q29", "priority": 2, "order": 12},
    {"code": "it", "name": "Италия", "qid": "Q38", "priority": 2, "order": 13},
    {"code": "pl", "name": "Польша", "qid": "Q36", "priority": 2, "order": 14},
    {"code": "cy", "name": "Кипр", "qid": "Q229", "priority": 3, "file": "cyprus.html"},
    {"code": "at", "name": "Австрия", "qid": "Q40", "priority": 3},
    {"code": "be", "name": "Бельгия", "qid": "Q31", "priority": 3},
    {"code": "nl", "name": "Нидерланды", "qid": "Q55", "priority": 3},
    {"code": "dk", "name": "Дания", "qid": "Q35", "priority": 3},
    {"code": "cz", "name": "Чехия", "qid": "Q213", "priority": 3},
    {"code": "pt", "name": "Португалия", "qid": "Q45", "priority": 3},
    {"code": "gr", "name": "Греция", "qid": "Q41", "priority": 3},
    {"code": "hu", "name": "Венгрия", "qid": "Q28", "priority": 3},
    {"code": "lv", "name": "Латвия", "qid": "Q211", "priority": 3},
    {"code": "sk", "name": "Словакия", "qid": "Q214", "priority": 3},
    {"code": "si", "name": "Словения", "qid": "Q215", "priority": 3},
    {"code": "hr", "name": "Хорватия", "qid": "Q224", "priority": 3},
    {"code": "ro", "name": "Румыния", "qid": "Q218", "priority": 3},
    {"code": "bg", "name": "Болгария", "qid": "Q219", "priority": 3},
    {"code": "is", "name": "Исландия", "qid": "Q189", "priority": 3},
    {"code": "mt", "name": "Мальта", "qid": "Q233", "priority": 3},
    {"code": "ua", "name": "Украина", "qid": "Q212", "priority": 3},
    {"code": "rs", "name": "Сербия", "qid": "Q403", "priority": 3},
)


def by_code(code):
    for country in COUNTRIES:
        if country["code"] == code:
            return country
    return None


def page_name(country):
    return country.get("file") or f"{country['code']}.html"


def ordered():
    return sorted(COUNTRIES, key=lambda country: (country["priority"], country.get("order", 50), country["name"]))

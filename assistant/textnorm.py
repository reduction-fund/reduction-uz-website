"""Приведение слов вопроса к общему виду, чтобы сравнивать написанное по-разному.

Один и тот же вопрос пишут новой и старой латиницей, кириллицей, с апострофами и без них,
русские слова — латиницей. Поэтому всё переводится в упрощённую латиницу без апострофов:

    «жамғарма», «jamg'arma», «jamğarma», «jamgarma» → jamgarma

Затем отбрасываются окончания («ссуду», «ssudani», «ссуды» → ssud) и слова одного смысла
сводятся вместе («кредит», «заём», «qarz» → ssud).
"""

import re
from functools import lru_cache

_CYRILLIC = {
    "а": "a", "б": "b", "в": "v", "г": "g", "ғ": "g", "д": "d", "е": "e", "ё": "yo", "ж": "j", "з": "z",
    "и": "i", "й": "y", "к": "k", "қ": "k", "л": "l", "м": "m", "н": "n", "о": "o", "ў": "o", "п": "p",
    "р": "r", "с": "s", "т": "t", "у": "u", "ф": "f", "х": "h", "ҳ": "h", "ц": "s", "ч": "ch", "ш": "sh",
    "щ": "sh", "ъ": "", "ы": "i", "ь": "", "э": "e", "ю": "yu", "я": "ya",
}  # fmt: skip
_LATIN = {"ö": "o", "ğ": "g", "ş": "sh", "ç": "ch", "ı": "i", "x": "h", "q": "k", "w": "v", "é": "e"}
_TABLE = str.maketrans({**_CYRILLIC, **_LATIN, **dict.fromkeys("ʻʼ‘’'`´\u0301", "")})

_DIGRAPHS = (("zh", "j"), ("kh", "h"), ("ts", "s"), ("ye", "e"))
_DOUBLE = re.compile(r"([a-z])\1+")
_TOKEN = re.compile(r"[a-z0-9]+")

CYRILLIC_RE = re.compile(r"[а-яёўқғҳ]", re.IGNORECASE)
UZBEK_CYRILLIC_RE = re.compile(r"[ўқғҳ]", re.IGNORECASE)


def fold(text: str) -> str:
    """Упрощённая латиница: без апострофов, двойных букв и различий x/h, q/k."""
    text = text.lower().replace("i̇", "i").translate(_TABLE)
    for source, target in _DIGRAPHS:
        text = text.replace(source, target)
    return _DOUBLE.sub(r"\1", text)


# Окончания каждого языка в упрощённом виде.
_ENDINGS = {
    "uz": (
        "dagi dagilar larning larni larga larda lardan larim laring lari lar ning ni ga ka da dan im ing imiz "
        "ingiz miz ngiz si i mi man siz sizlar digan gan kan ish ishi sh mok mokchi mokchiman yapman yapti yapsiz aman "
        "asan adi aydi ydi di amiz sam sang sa ib b a ay oy ganman ganda gandan ishni ishga ishda likni ligi lik lar "
        "edi olaman olmayman olmasam olmadim mayman masa masam sizmi bormi"
    ),
    "ru": (
        "ami yami ogo ego omu emu oy ey iy ie oe aya yaya uyu yuyu ih im imi om em ov ev am ah yam yah ya yu iya iyu "
        "ii iey u i e o a y it at et ut yat yut ayut ayet uyet uyu uyut li la lo l t t sya aya niye niya niyu niyem "
        "ite ete ayete ayu ish esh aesh yete im em iv av"
    ),
    "en": "s es ed ing ly er ies y e",
}
_ENDINGS = {lang: sorted(set(line.split()), key=len, reverse=True) for lang, line in _ENDINGS.items()}
_VOWELS = "aeiouy"
_MIN_STEM = 4


@lru_cache(maxsize=50000)
def stem(word: str, family: str) -> str:
    """Основа слова (упрощённого): без окончаний, обычно не короче четырёх букв."""
    if word.isdigit():
        return word
    for _ in range(4):
        for ending in _ENDINGS[family]:
            if word.endswith(ending) and len(word) - len(ending) >= _MIN_STEM:
                word = word[: -len(ending)]
                break
        else:
            break
    # «суда», «қарзи», «вами»: у коротких слов отбрасываем только последнюю гласную
    if len(word) == _MIN_STEM and word[-1] in _VOWELS:
        word = word[:-1]
    return word


def family(lang: str) -> str:
    """Окончания узбекского языка одинаковы для обеих письменностей."""
    return "uz" if lang.startswith("uz") else lang


# Слова одного смысла: любая форма заменяется первым словом строки.
_SYNONYMS = """
ссуда ссуду суда кредит займ заём заем займа займы қарз qarz loan loans credit borrow ssuda рассрочка қарзим
субсидия subsidiya субсидию subsidy subsidies субсидий
грант grant grants
заявка заявку заявление заявления ariza ариза arizam murojaat мурожаат application apply обратиться обращение
вернуть возврат возвращать возврата погасить погашение qaytarish қайтариш qaytaraman qaytaramiz repay repayment return
заплатить оплатить оплата оплаты платить выплатить выплачивать платёж платежи платеж
заплатить tolash tolayman tolov тўлаш тўлов pay payment payments
документы документ документов hujjat ҳужжат hujjatlar document documents papers справка справки spravka
сколько qancha қанча necha неча much
как how qanday қандай порядок порядке тартиб tartib tartibi procedure способ способы usul усул ways way
где qayerda қаерда qaerda qayerdan where
куда qayerga қаерга
когда qachon қачон when
кто кому кого kim kimga ким кимга kimlar кимлар kimlarga кимларга who whom
почему зачем nega нега why
получить получу получить взять возьму брать беру дают дадут дадите даёте выдают выдаёте выдаётся дать выдать оформить
получить оформляют предоставляете olish олиш olaman оламан olsam олсам olsa олса olsak олмокчиман olmoqchiman
получить olmoqchi berasizmi berasizlar
получить beriladi берилади berish бериш beradi беради берасизми берасизларми get give given receive
потратить потратил потратила потрачу sarflash sarfladim sarflasam сарфлаш сарфладим сарфласам spend spent
купить покупка покупку приобрести sotib сотиб buy purchase
попасть войти включить включают войдёт входит входят kirish кириш kiradi киради join
отказ отказали отказывают отказать rad refused refusal rejected
просрочка просрочил просрочить опоздал kechiktirdim кечиктирдим kechiksa overdue late
отсрочка отложить перенести kechiktirish кечиктириш postpone delay
срок сроки muddat муддат term
сумма сумму размер miqdor миқдор summa amount
процент проценты процентов беспроцентная беспроцентный foizsiz фоизсиз foiz фоиз interest percent
оборудование оборудования станок инструменты uskuna ускуна asbob dastgoh equipment tools machine
теплица теплицу теплицы парник issiqxona иссиқхона teplitsa greenhouse
скважина скважину quduq қудуқ well
насос насосы nasos pump
полив орошение sugorish суғориш irrigation
семена семян рассада саженцы urug уруғ kochat кўчат seeds seedlings
аренда аренду арендовать ijara ижара rent lease renting
ученик ученика учеников ученики shogird шогирд apprentice apprentices
руководство руководитель директор начальник rahbar rahbariyat раҳбар раҳбарият leadership director
ремесленник ремесленнику ремесленников hunarmand ҳунарманд artisan craftsman
надомник надомников надомного kasanachi касаначи
кокон коконы коконов пилла pilla cocoon cocoons
шелкопряд шелкопряда шелководство шелководам ipak silkworm silk
солнечный солнечные солнечных quyosh қуёш solar
панель панели panel panellari panels
тюрьма тюрьмы заключённый заключённым колония qamoq қамоқ prison prisoner prisoners
предприниматель предпринимателю предпринимателей tadbirkor тадбиркор entrepreneur entrepreneurs
бизнес бизнеса biznes business
безработный безработным безработные ishsiz ишсиз unemployed
реестр реестре реестра соцреестр соцреестре reyestr рейестр register registry
дехканское дехканским дехканину дехканин фермер фермерам фермеру dehqon деҳқон dehqonga fermer farm farmer farmers
хозяйство хозяйству хозяйстве xojaligi xojaligiga хўжалиги xojalik
сельское сельхоз qishloq қишлоқ agriculture agricultural
фонд фонда фонде jamgarma жамғарма fund
махалля махалли mahalla маҳалла
помощник yordamchi ёрдамчи assistant
помощь помогите yordam ёрдам kumak komak help support
деньги денег pul пул money cash
оператор operator сотрудник специалист xodim ходим human
телефон телефона telefon phone number raqam рақам номер
адрес manzil манзил address
контакты контакт kontakt contacts contact
представитель представители представляет vakil вакил representative representatives
регион регионы область области вилоят viloyat viloyati viloyatida вилояти вилоятида region regions район туман
регион tuman district
регион ташкент ташкенте toshkent тошкент tashkent самарканд самарканде samarqand самарқанд samarkand бухара бухаре
регион buxoro бухоро bukhara фергана фергане fargona фарғона fergana андижан андижане andijon андижон andijan
регион наманган намангане namangan навои navoiy навоий хорезм хорезме xorazm хоразм khorezm ургенч джизак джизаке
регион jizzax жиззах jizzakh кашкадарья кашкадарье qashqadaryo қашқадарё kashkadarya карши сурхандарья сурхандарье
регион surxondaryo сурхондарё surkhandarya термез сырдарья сырдарье sirdaryo сирдарё syrdarya гулистан
регион каракалпакстан каракалпакстане qoraqalpogiston қорақалпоғистон karakalpakstan нукус nukus
взятка взятку pora пора bribe
коррупция коррупции korrupsiya corruption
брв бҳм bhm bcv брвсы
мрот mhtekm мҳтэкм
долг долга задолженность owe debt qarzdorlik
договор договора shartnoma шартнома agreement contract
мошенники мошенник firibgar scam fraud
кооператив cooperative kooperativ
реклама рекламу reklama advertising
сайт сайта sayt website site
пенсия пенсию pensiya pension
пособие пособия nafaqa нафақа benefit benefits
лечение лечиться операция операцию davolanish даволаниш treatment surgery
свадьба свадьбу toy тўй wedding
квартира квартиру жильё ипотека ipoteka mortgage flat
учёба учёбу контракт kontrakt university studies
закон закона законы qonun қонун law laws
постановление постановления qaror қарор resolution
скоринг skoring scoring
здравствуйте привет салом salom assalomu ассалому alaykum алайкум hello hi добрый good
спасибо рахмат rahmat thank thanks
"""


def _build_synonyms(kind: str) -> dict[str, str]:
    table: dict[str, str] = {}
    for line in _SYNONYMS.strip().splitlines():
        group = [fold(word) for word in line.split()]
        for word in group:
            table.setdefault(word, group[0])
            table.setdefault(stem(word, kind), group[0])
    return table


SYNONYMS = {kind: _build_synonyms(kind) for kind in _ENDINGS}

# Слова, которые после отбрасывания окончаний совпали бы с другими.
EXACT = {fold(word): value for word, value in {"суд": "court", "судом": "court", "нечем": "nechem"}.items()}

# Слова, которые есть в любом вопросе и ничего не говорят о теме.
_FILLERS = {
    "ru": """
я мне меня мой моя моё мои моему мы нам нас наш вы вам вас ваш ваши он она они и а но или же ли бы в во на по под
за из от до с со у к ко о об при для без это этот эта эти то тот та так хочу хотел хотела хотим могу может можем
можно нужно надо нужна нужен нужны пожалуйста скажите подскажите расскажите объясните есть будет быть если что чтобы
там тут здесь ещё уже очень просто вообще какой какая какие какую каких каком такое такой ваша него неё их
сейчас сегодня делать сделать начать начинать чего
можете можешь можно-ли узнать знать значит означает хотелось интересует вопрос себе свой свою своё
""",
    "uz": """
men menga mening meni biz bizga siz sizga sizning bu shu va yoki ham uchun bilan kerak mumkin iltimos ayting bering
boladi bolsa bolsam bolar ekan bormi bor edi esa agar lekin haqida haqda boyicha qanaqa nima kabi deb shunday hozir
qilish qilaman qilsa qilsam qilib qilmoqchiman qilinadi bilish bilmoqchiman bilsam bilmoqchi mumkinmi istayman
xohlayman
мен менга менинг биз сиз бу шу ва ёки ҳам учун билан керак мумкин илтимос бўлади бўлса борми бор нима ҳозир
қилиш қиламан қилса қилсам қилиб қилинади билиш билмоқчиман билсам истайман хоҳлайман
ҳақида бўйича
""",
    "en": """
i me my we our you your the a an is are am be do does did can could would should will to of in on for at by with
and or it this that these those please tell what which from as about there have has want need know knowing mean means
like now
""",
}
FILLERS_BY_FAMILY = {kind: frozenset(fold(word) for word in text.split()) for kind, text in _FILLERS.items()}
FILLERS = frozenset().union(*FILLERS_BY_FAMILY.values())

# Вопросительные слова и «получить», «взять»: помогают различить вопросы об одном и том же,
# но сами тему не задают.
QUESTION_WORDS = frozenset(fold(word) for word in "как где куда когда кто почему сколько получить".split())
# Весят меньше остальных: вопросительные слова, «Фонд» (подразумевается всегда) и названия регионов.
LIGHT = QUESTION_WORDS | {fold(word) for word in "фонд регион".split()}


# Длинные слова-пустышки узнаём и с другими окончаниями: «qilmoqchi», «знаю».
_FILLER_STEMS = {
    kind: {stem(word, kind) for word in FILLERS if len(word) > 4} - set(SYNONYMS[kind]) - set(SYNONYMS[kind].values())
    for kind in _ENDINGS
}


def raw_words(text: str) -> list[str]:
    """Все слова текста в упрощённом виде — чтобы узнать язык вопроса."""
    return _TOKEN.findall(fold(text))


def words(text: str) -> list[str]:
    """Слова текста в упрощённом виде, без слов-пустышек."""
    return [word for word in raw_words(text) if word not in FILLERS and (len(word) > 1 or word.isdigit())]


def tokens(text: str, lang: str) -> list[str]:
    """Основы слов с учётом синонимов — то, что сравнивает поиск."""
    kind = family(lang)
    synonyms = SYNONYMS[kind]
    result = []
    for word in words(text):
        if word in EXACT:
            result.append(EXACT[word])
            continue
        base = stem(word, kind)
        word = synonyms.get(word) or synonyms.get(base, base)
        if word not in _FILLER_STEMS[kind]:
            result.append(word)
    return result


def edit_distance(a: str, b: str, limit: int) -> int:
    """Расстояние Дамерау — Левенштейна (опечатки); если больше ``limit``, вернёт limit + 1."""
    if abs(len(a) - len(b)) > limit:
        return limit + 1
    before, previous = None, list(range(len(b) + 1))
    for i, char_a in enumerate(a, start=1):
        current = [i]
        for j, char_b in enumerate(b, start=1):
            cost = min(previous[j] + 1, current[j - 1] + 1, previous[j - 1] + (char_a != char_b))
            if before is not None and i > 1 and j > 1 and char_a == b[j - 2] and a[i - 2] == char_b:
                cost = min(cost, before[j - 2] + 1)
            current.append(cost)
        if min(current) > limit:
            return limit + 1
        before, previous = previous, current
    return previous[-1]

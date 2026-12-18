# Районы и города в Telegram-боте: справочник и проверка

Справочник шага «Район или город» (`antikor/districts.py`). Состояние на 18.12.2026.

## 1. Итог

| Регион | Районов по SIAT (2026) | Районов в боте | Городов в боте | Пунктов | Было в первой версии PR #15 (районы + города) |
|---|---|---|---|---|---|
| Город Ташкент | 12 | 12 | 0 | 12 | 11 + 0 |
| Ташкентская область | 15 | 15 | 7 | 22 | 15 + 4 |
| Андижанская область | 14 | 14 | 2 | 16 | 14 + 2 |
| Бухарская область | 11 | 11 | 2 | 13 | 11 + 2 |
| Джизакская область | 12 | 12 | 1 | 13 | 12 + 1 |
| Кашкадарьинская область | 14 | 14 | 2 | 16 | 13 + 1 |
| Навоийская область | 8 | 8 | 3 | 11 | 8 + 2 |
| Наманганская область | 13 | 13 | 1 | 14 | 11 + 1 |
| Самаркандская область | 14 | 14 | 2 | 16 | 14 + 2 |
| Сурхандарьинская область | 14 | 14 | 1 | 15 | 14 + 1 |
| Сырдарьинская область | 8 | 8 | 3 | 11 | 8 + 3 |
| Ферганская область | 15 | 15 | 4 | 19 | 15 + 4 |
| Хорезмская область | 11 | 11 | 2 | 13 | 10 + 1 |
| Республика Каракалпакстан | 16 | 16 | 1 | 17 | 15 + 1 |
| **Всего** | **177** | **177** | **31** | **208** | 171 + 25 = 196 |

- **Районы — 177**, как у Национального комитета по статистике на 2026 год. Совпадает
  число по каждому региону, и каждое русское название совпадает с SIAT внутри своего
  региона (проверено скриптом по всем пунктам). В это число входят 12 районов Ташкента и
  2 района в составе города Наманган.
- **Города областного (республиканского) подчинения — 31**, самостоятельные пункты выбора.
  Города районного подчинения, городские посёлки, кишлаки и махалли не включены.
- Дублей нет: коды и надписи кнопок уникальны внутри региона.

## 2. Источники

1. **Нацкомстат, SIAT, показатель 2.01.01.0036 «Районы»** (обновлён 12.06.2026): состав и
   число районов по годам 2010–2026, названия на русском, узбекском (латиница и кириллица)
   и английском — https://siat.stat.uz/data/307/?lang=ru (а также `uz`, `uzc`, `en`).
2. **Действующие акты Президента и Кабинета Министров с перечнями районов** (lex.uz, на
   узбекском латиницей; русских и кириллических текстов у этих актов на lex.uz нет):
   - ПП-49 от 05.02.2026, приложения 5–7 — https://lex.uz/uz/acts/-8038302
   - ПП-48 от 05.02.2026 — https://lex.uz/uz/docs/-8037375
   - УП-190 от 23.10.2025 — https://lex.uz/uz/docs/-7792559
   - ПП-12 от 17.01.2025 — https://lex.uz/uz/docs/-7327821
   - постановление Кабмина № 783 от 25.11.2024 — https://lex.uz/uz/docs/-7233437
   - ПП-234 от 25.06.2024 — https://lex.uz/uz/docs/-6997838
   - УП-5 от 04.01.2024 — https://lex.uz/uz/docs/-6732832

   В этих актах есть все 208 пунктов справочника. Для кириллицы дополнительно использован
   ПП-232 от 20.07.2023 (есть кириллический текст) — https://lex.uz/docs/-6539890
3. **Акты о районах в составе города Наманган** (lex.uz, только на узбекском):
   - Давлатабадский район — постановление Сената SQ-136-IV от 11.09.2020 (4 686 га,
     25 махаллей города) — https://lex.uz/ru/docs/-5372644; постановление Кабмина № 718
     от 12.11.2020 о хокимияте района — https://lex.uz/docs/-5096171;
   - Янги Наманганский район — постановление Законодательной палаты 873-IV от 19.04.2021
     (8 223 га, 24 махалли города; одобрено Сенатом) — https://lex.uz/uz/docs/-5423262.
4. **Порталы хокимиятов** (gov.uz): областные, раздел «Города и районы», например
   https://gov.uz/oz/namangan/departments/regional, и районные (gov.uz/oz/quyichirchiq,
   /ortachirchiq, /yuqorichirchiq) — для перекрёстной проверки. Состав по всем 14 регионам
   совпал с SIAT.
5. Справочник https://www.goldenpages.uz/administrative/ — только для сверки городов (неофициальный).

Классификатор СОАТО (lib.stat.uz, stat.uz) из среды разработки недоступен (ответ 403),
поэтому коды СОАТО не использованы. Код пункта в боте — собственный постоянный ключ.

## 3. Правило выбора названий

Порядок: действующие нормативные акты → официальные государственные источники (SIAT) →
портал хокимията. Названия не приводятся к единообразию, если источники его не дают.

- **Состав** — по SIAT.
- **Узбекская латиница** — по действующим актам из раздела 2. Все 208 пунктов в них есть.
  Если акты расходятся, берётся написание большинства актов, в том числе самых новых —
  ПП-48 и ПП-49 от 05.02.2026. Где SIAT пишет иначе, принято написание актов (раздел 5.2).
- **Узбекская кириллица** — по SIAT. Если латиница по актам отличается от SIAT,
  кириллица приведена в соответствие с ней: по кириллическому тексту ПП-232 или порталу
  хокимията, иначе по соответствию букв (h → ҳ, x → х).
- **Русские** — по SIAT для всех пунктов, даже если отличаются от привычных.
  Для двух районов Намангана русских названий в SIAT и в актах нет — взяты с портала
  хокимията Наманганской области.
- **Английские** — по SIAT, кроме явных ошибок (раздел 5.5).
- Порталы хокимиятов — для проверки. Во всех 12 районах, где латиница SIAT расходится с
  актами, порталы пишут как акты. Портал расходится с актами в одном районе (Kegayli вместо
  Kegeyli) — принято по актам.
- В боте узбекская латиница выводится новыми буквами Ö Ğ Ş Ç (по требованию заказчика),
  в таблицах ниже — так же.

## 4. Наманган: город и районы в его составе

По актам выше Давлатабадский и Янги Наманганский районы образованы **в составе города
Наманган** из его махаллей (25 и 24 махалли, перечислены в актах); у каждого свой хокимият.
Остальные махалли города в эти районы не входят и подчиняются городу напрямую.
SIAT учитывает эти два района в числе 177 (строка «Город Наманган» — 2 района).

Чтобы выбор был однозначным, в боте это сделано вторым уровнем:

1. В списке Наманганской области — «г. Наманган» и 11 районов области
   (Наманганский район области — отдельный пункт, он не входит в город).
2. После «г. Наманган» бот спрашивает: «Город Наманган: выберите район. Если ваша махалля
   не входит ни в один из них, нажмите «Другая часть города».» Кнопки: «Давлатабадский
   район», «Янги Наманганский район», «Другая часть города», «⬅️ Назад».
3. В обращении сохраняется `davlatobod`, `yangi_namangan` или `namangan_city`; в карточке —
   «Наманганская область, Давлатабадский район (г. Наманган)».

Так три варианта не пересекаются по территории. По той же схеме позже добавятся махалли.

## 5. Спорные позиции

### 5.1. Три района Ташкентской области: Quyi Chirchiq, Oʻrta Chirchiq, Yuqori Chirchiq

Каждое название проверено отдельно, без приведения к общему виду.

| Район | В боте | Нормативные акты | SIAT | Хокимият |
|---|---|---|---|---|
| Куйичирчикский | **Quyi Chirchiq**, **Қуйи Чирчиқ** | раздельно: ПП-49, ПП-48 (2026), УП-190, ПП-12 (2025), ПП-234, УП-5 (2024); слитно: КМ-783 (2024), постановление Законодательной палаты 443-IV (2020) | Quyichirchiq, Қуйичирчиқ | Quyi Chirchiq |
| Уртачирчикский | **Oʻrta Chirchiq**, **Ўрта Чирчиқ** | раздельно: ПП-48 (2026), УП-190, ПП-12 (2025), ПП-234, УП-5 (2024), ПП-232 (2023, кириллица «Ўрта Чирчиқ»); слитно: КМ-783 (2024), 443-IV (2020), один раз в ПП-12 | Oʻrtachirchiq, Ўртачирчиқ | Oʻrta Chirchiq |
| Юкоричирчикский | **Yuqori Chirchiq**, **Юқори Чирчиқ** | раздельно: ПП-48 (2026), УП-190, ПП-12 (2025), ПП-234, УП-5 (2024), ПП-232 (2023, кириллица «Юқори Чирчиқ»); слитно: КМ-783 (2024) | Yuqorichirchiq, Юқоричирчиқ | Yuqori Chirchiq |

Итог: все три района пишутся раздельно. Причина не в единообразии: так каждое название
пишут большинство действующих актов, в том числе самые новые (ПП-48 от 05.02.2026 называет
все три), и порталы хокимиятов. Слитное написание — в SIAT, постановлении Кабмина № 783 и
акте 2020 года. Нашёлся также проект постановления Законодательной палаты 2023 года о
Янги-Ташкентском районе со слитным написанием (https://regulation.gov.uz/uz/d/88141): он
не принят, района нет в SIAT, поэтому не учитывался. Русские (Куйичирчикский,
Уртачирчикский, Юкоричирчикский) и английские названия — по SIAT. Портал хокимията области
по-русски пишет «Нижнечирчикский» — не принято, русские названия по SIAT.

### 5.2. Другие расхождения в написании (принято по правилу раздела 3)

| Регион | В боте (по актам) | Иначе пишут |
|---|---|---|
| Каракалпакстан | Ellikqalʼa, Элликқалъа — все акты; хокимият Ellikqaʼla | SIAT: Ellikkala, «Елликкала» |
| Каракалпакстан | Kegeyli — все акты, SIAT | хокимият: Kegayli |
| Каракалпакстан | Qonlikoʻl, Қонликўл — ПП-49 и другие акты | SIAT: Qanlikoʻl, Қанликўл |
| Андижанская обл. | Marhamat, Марҳамат — все акты, хокимият | SIAT: Marxamat, Мархамат |
| Андижанская обл. | Shahrixon, Шаҳрихон — акты | SIAT: Shaxrixon, Шахрихон |
| Самаркандская обл. | Toyloq, Тойлоқ — ПП-48, УП-190, ПП-234, ПП-12, хокимият | SIAT и КМ-783: Tayloq, Тайлоқ (в ПП-12 встречаются оба) |
| Ферганская обл. | Bagʻdod, Бағдод — все акты | SIAT: Bogʻdod, Боғдод (один раз и в ПП-12) |
| Ферганская обл. | Uchkoʻprik — акты, SIAT | один раз в ПП-12: Uchqoʻprik |
| Хорезмская обл. | Hazorasp, Ҳазорасп — все акты, хокимият | SIAT: Xazorasp, Хазорасп |
| Хорезмская обл. | Tuproqqalʼa — акты, SIAT | КМ-783: Tuproqqala |
| г. Ташкент | Sergeli, Shayxontohur, Шайхонтоҳур — акты, хокимият | SIAT: Sirgʻali, Shayxontoxur, Шайхонтохур |
| Самаркандская обл. | Паяриқ — SIAT (кириллических текстов актов нет) | хокимият: Пайариқ |
| Сырдарьинская обл. | Янгийер шаҳри — SIAT | хокимият: Янгиер |

### 5.3. Русские названия по SIAT вместо привычных

Шароф-Рашидовский (было Шараф-Рашидовский), Янгиободский (Янгиабадский), Касбинский
(Касбийский), Бандихонский (Бандиханский), Хавасский (Хавастский), Тайлякский (Тайлакский),
Жалакудукский (Джалакудукский), Яшнободский (Яшнабадский), Мирзо Улугбекский (Мирзо-Улугбекский),
Бустонский (хокимият: Бустанский).

### 5.4. Районы Намангана

Русские «Давлатабадский» и «Янги Наманганский» — по порталу хокимията (в SIAT и актах их нет;
встречается также «Янги-Наманганский»). Английские — Davlatabad, Yangi Namangan.

### 5.5. Английские названия

Взяты из SIAT. Все 221 строка SIAT проверены скриптом: нелатинские символы, слипшиеся и
двойные пробелы, несовпадение с русским и узбекским названием. Найдены и исправлены:

- Гузарский район: «Gissar» (другой топоним) → **Guzor**. В коде этого названия нет нигде:
  код пункта `guzor`, «Gissar» встречается только в этом отчёте;
- Жалакудукский: «Jalаquduk» с кириллической «а» → **Jalaquduk**;
- Ханабад: «Khanabadcity» → **Khanabad** city; лишние пробелы убраны.

SIAT непоследователен: одни названия даны по-узбекски (Zomin, Pop, Kattaqo'rg'on city), другие —
по-русски (Naryn, Kasan, Kattakurgan district). Это не ошибки, оставлено как в SIAT; при желании
английские названия можно привести к одной системе отдельно.

### 5.6. Прочее

- **Шаргунь** — goldenpages называет его городом республиканского подчинения Сурхандарьинской
  области; SIAT и хокимият области — нет. В бот не включён.
- **Тахиаташ** — по SIAT район (с 2018 года), отдельным городом не указан.

## 6. Изменения относительно первой версии PR #15 (196 → 208 пунктов)

- **Добавлены районы (6):** Бозатауский (Каракалпакстан, с 2020), Кукдалинский (Кашкадарья,
  2022), Тупроккалинский (Хорезм, 2021), Янгихаётский (Ташкент, 2021), Давлатабадский (2020)
  и Янги Наманганский (2021) — в составе г. Наманган. Годы — по SIAT и актам.
- **Добавлены города (6):** Шахрисабз, Газган, Нурафшон, Ахангаран, Янгиюль, Хива.
- **Переименованы:** Бозский → Бустонский (Boʻston); Karman → Karmana; Sirgʻali → Sergeli;
  Bandihon → Bandixon.
- Удалённых районов нет; по SIAT число районов (177) не менялось с 2022 года.

## 7. Хранение и совместимость

- `Appeal.district` хранит код (`ishtixon`, `samarqand_city`, `davlatobod`); миграция
  `0007_appeal_district` (AddField, пустое значение по умолчанию). Код пункта не зависит от
  написания названия: при переименовании код не меняют.
- Обращения, поданные до шага «Район», показываются без района («—»). Если код когда-нибудь
  уберут из справочника, в обращении останется и будет виден сам код.
- Тесты: каждый из 208 пунктов сохраняется в базе и отображается; новые районы и города
  проходят весь путь в боте; число районов и городов по регионам сверяется с SIAT; дублей нет;
  названия есть на 4 языках; надписи кнопок помещаются на экране телефона.
- **Махалли** добавятся третьим уровнем так же, как районы Намангана: строки с типом
  «район/город > код родителя» и отдельный вопрос после выбора района; код махалли будет
  храниться в отдельном поле вместе с кодом района.

## 8. Полный справочник

### Город Ташкент — районов: 12, городов: 0

| Код | Тип | Русский | Oʻzbekcha (lotin) | Ўзбекча (кирилл) | English |
|---|---|---|---|---|---|
| `bektemir` | район | Бектемирский район | Bektemir tumani | Бектемир тумани | Bektemir district |
| `chilonzor` | район | Чиланзарский район | Çilonzor tumani | Чилонзор тумани | Chilanzar district |
| `mirobod` | район | Мирабадский район | Mirobod tumani | Миробод тумани | Mirabad district |
| `mirzo_ulugbek` | район | Мирзо Улугбекский район | Mirzo Uluğbek tumani | Мирзо Улуғбек тумани | Mirzo Ulugbek district |
| `olmazor` | район | Алмазарский район | Olmazor tumani | Олмазор тумани | Almazar district |
| `sergeli` | район | Сергелийский район | Sergeli tumani | Сергели тумани | Sergeli district |
| `shayxontohur` | район | Шайхантахурский район | Şayxontohur tumani | Шайхонтоҳур тумани | Shaykhantakhur district |
| `uchtepa` | район | Учтепинский район | Uçtepa tumani | Учтепа тумани | Uchtepa district |
| `yakkasaroy` | район | Яккасарайский район | Yakkasaroy tumani | Яккасарой тумани | Yakkasaray district |
| `yangihayot` | район | Янгихаётский район | Yangihayot tumani | Янгиҳаёт тумани | Yangikhayot district |
| `yashnobod` | район | Яшнободский район | Yaşnobod tumani | Яшнобод тумани | Yashnabad district |
| `yunusobod` | район | Юнусабадский район | Yunusobod tumani | Юнусобод тумани | Yunusabad district |

### Ташкентская область — районов: 15, городов: 7

| Код | Тип | Русский | Oʻzbekcha (lotin) | Ўзбекча (кирилл) | English |
|---|---|---|---|---|---|
| `angren_city` | город | город Ангрен | Angren şahri | Ангрен шаҳри | Angren city |
| `bekobod_city` | город | город Бекабад | Bekobod şahri | Бекобод шаҳри | Bekabad city |
| `chirchiq_city` | город | город Чирчик | Çirçiq şahri | Чирчиқ шаҳри | Chirchik city |
| `nurafshon_city` | город | город Нурафшон | Nurafşon şahri | Нурафшон шаҳри | Nurafshan city |
| `ohangaron_city` | город | город Ахангаран | Ohangaron şahri | Оҳангарон шаҳри | Akhangaran city |
| `olmaliq_city` | город | город Алмалык | Olmaliq şahri | Олмалиқ шаҳри | Almalyk city |
| `yangiyol_city` | город | город Янгиюль | Yangiyöl şahri | Янгийўл шаҳри | Yangiyul city |
| `bekobod` | район | Бекабадский район | Bekobod tumani | Бекобод тумани | Bekabad district |
| `boka` | район | Букинский район | Böka tumani | Бўка тумани | Buka district |
| `bostonliq` | район | Бостанлыкский район | Böstonliq tumani | Бўстонлиқ тумани | Bostanlyk district |
| `chinoz` | район | Чиназский район | Çinoz tumani | Чиноз тумани | Chinaz district |
| `ohangaron` | район | Ахангаранский район | Ohangaron tumani | Оҳангарон тумани | Akhangaran district |
| `oqqorgon` | район | Аккурганский район | Oqqörğon tumani | Оққўрғон тумани | Akkurgan district |
| `ortachirchiq` | район | Уртачирчикский район | Örta Çirçiq tumani | Ўрта Чирчиқ тумани | Urtachirchik district |
| `parkent` | район | Паркентский район | Parkent tumani | Паркент тумани | Parkent district |
| `piskent` | район | Пскентский район | Piskent tumani | Пискент тумани | Piskent district |
| `qibray` | район | Кибрайский район | Qibray tumani | Қибрай тумани | Kibray district |
| `quyichirchiq` | район | Куйичирчикский район | Quyi Çirçiq tumani | Қуйи Чирчиқ тумани | Kuyichirchik district |
| `toshkent` | район | Ташкентский район | Toşkent tumani | Тошкент тумани | Tashkent district |
| `yangiyol` | район | Янгиюльский район | Yangiyöl tumani | Янгийўл тумани | Yangiyul district |
| `yuqorichirchiq` | район | Юкоричирчикский район | Yuqori Çirçiq tumani | Юқори Чирчиқ тумани | Yukorichirchik district |
| `zangiota` | район | Зангиатинский район | Zangiota tumani | Зангиота тумани | Zangiata district |

### Андижанская область — районов: 14, городов: 2

| Код | Тип | Русский | Oʻzbekcha (lotin) | Ўзбекча (кирилл) | English |
|---|---|---|---|---|---|
| `andijon_city` | город | город Андижан | Andijon şahri | Андижон шаҳри | Andijan city |
| `xonobod_city` | город | город Ханабад | Xonobod şahri | Хонобод шаҳри | Khanabad city |
| `andijon` | район | Андижанский район | Andijon tumani | Андижон тумани | Andijan district |
| `asaka` | район | Асакинский район | Asaka tumani | Асака тумани | Asaka district |
| `baliqchi` | район | Балыкчинский район | Baliqçi tumani | Балиқчи тумани | Balykchi district |
| `boston` | район | Бустонский район | Böston tumani | Бўстон тумани | Bustan district |
| `buloqboshi` | район | Булакбашинский район | Buloqboşi tumani | Булоқбоши тумани | Bulakbashi district |
| `izboskan` | район | Избасканский район | Izboskan tumani | Избоскан тумани | Izbaskan district |
| `jalaquduq` | район | Жалакудукский район | Jalaquduq tumani | Жалақудуқ тумани | Jalaquduk district |
| `marhamat` | район | Мархаматский район | Marhamat tumani | Марҳамат тумани | Markhamat district |
| `oltinkol` | район | Алтынкульский район | Oltinköl tumani | Олтинкўл тумани | Altynkul district |
| `paxtaobod` | район | Пахтаабадский район | Paxtaobod tumani | Пахтаобод тумани | Pakhtaabad district |
| `qorgontepa` | район | Кургантепинский район | Qörğontepa tumani | Қўрғонтепа тумани | Kurgantepa district |
| `shahrixon` | район | Шахриханский район | Şahrixon tumani | Шаҳрихон тумани | Shakhrikhan district |
| `ulugnor` | район | Улугнорский район | Uluğnor tumani | Улуғнор тумани | Ulugnor district |
| `xojaobod` | район | Ходжаабадский район | Xöjaobod tumani | Хўжаобод тумани | Khojaabad district |

### Бухарская область — районов: 11, городов: 2

| Код | Тип | Русский | Oʻzbekcha (lotin) | Ўзбекча (кирилл) | English |
|---|---|---|---|---|---|
| `buxoro_city` | город | город Бухара | Buxoro şahri | Бухоро шаҳри | Bukhara city |
| `kogon_city` | город | город Каган | Kogon şahri | Когон шаҳри | Kagan city |
| `buxoro` | район | Бухарский район | Buxoro tumani | Бухоро тумани | Bukhara district |
| `gijduvon` | район | Гиждуванский район | Ğijduvon tumani | Ғиждувон тумани | Gijduvan district |
| `jondor` | район | Жондорский район | Jondor tumani | Жондор тумани | Jondor district |
| `kogon` | район | Каганский район | Kogon tumani | Когон тумани | Kagan district |
| `olot` | район | Алатский район | Olot tumani | Олот тумани | Alat district |
| `peshku` | район | Пешкунский район | Peşku tumani | Пешку тумани | Peshkun district |
| `qorakol` | район | Каракульский район | Qoraköl tumani | Қоракўл тумани | Karakul district |
| `qorovulbozor` | район | Караулбазарский район | Qorovulbozor tumani | Қоровулбозор тумани | Qorovulbozor district |
| `romitan` | район | Ромитанский район | Romitan tumani | Ромитан тумани | Romitan district |
| `shofirkon` | район | Шафирканский район | Şofirkon tumani | Шофиркон тумани | Shafirkan district |
| `vobkent` | район | Вабкентский район | Vobkent tumani | Вобкент тумани | Vobkent district |

### Джизакская область — районов: 12, городов: 1

| Код | Тип | Русский | Oʻzbekcha (lotin) | Ўзбекча (кирилл) | English |
|---|---|---|---|---|---|
| `jizzax_city` | город | город Джизак | Jizzax şahri | Жиззах шаҳри | Jizzakh city |
| `arnasoy` | район | Арнасайский район | Arnasoy tumani | Арнасой тумани | Arnasay district |
| `baxmal` | район | Бахмальский район | Baxmal tumani | Бахмал тумани | Bakhmal district |
| `dostlik` | район | Дустликский район | Döstlik tumani | Дўстлик тумани | Dustlik district |
| `forish` | район | Фаришский район | Foriş tumani | Фориш тумани | Farish district |
| `gallaorol` | район | Галляаральский район | Ğallaorol tumani | Ғаллаорол тумани | Gallaaral district |
| `mirzachol` | район | Мирзачульский район | Mirzaçöl tumani | Мирзачўл тумани | Mirzachul district |
| `paxtakor` | район | Пахтакорский район | Paxtakor tumani | Пахтакор тумани | Pakhtakor district |
| `sharof_rashidov` | район | Шароф-Рашидовский район | Şarof Raşidov tumani | Шароф Рашидов тумани | Sharof Rashidov district |
| `yangiobod` | район | Янгиободский район | Yangiobod tumani | Янгиобод тумани | Yangiabad district |
| `zafarobod` | район | Зафарабадский район | Zafarobod tumani | Зафаробод тумани | Zafarabad district |
| `zarbdor` | район | Зарбдарский район | Zarbdor tumani | Зарбдор тумани | Zarbdar district |
| `zomin` | район | Зааминский район | Zomin tumani | Зомин тумани | Zomin district |

### Кашкадарьинская область — районов: 14, городов: 2

| Код | Тип | Русский | Oʻzbekcha (lotin) | Ўзбекча (кирилл) | English |
|---|---|---|---|---|---|
| `qarshi_city` | город | город Карши | Qarşi şahri | Қарши шаҳри | Karshi city |
| `shahrisabz_city` | город | город Шахрисабз | Şahrisabz şahri | Шаҳрисабз шаҳри | Shakhrisabz city |
| `chiroqchi` | район | Чиракчинский район | Çiroqçi tumani | Чироқчи тумани | Chirakchi district |
| `dehqonobod` | район | Дехканабадский район | Dehqonobod tumani | Деҳқонобод тумани | Dehkanabad district |
| `guzor` | район | Гузарский район | Ğuzor tumani | Ғузор тумани | Guzor district |
| `kasbi` | район | Касбинский район | Kasbi tumani | Касби тумани | Kasbi district |
| `kitob` | район | Китабский район | Kitob tumani | Китоб тумани | Kitab district |
| `kokdala` | район | Кукдалинский район | Kökdala tumani | Кўкдала тумани | Kukdala district |
| `koson` | район | Касанский район | Koson tumani | Косон тумани | Kasan district |
| `mirishkor` | район | Миришкорский район | Mirişkor tumani | Миришкор тумани | Mirishkor district |
| `muborak` | район | Мубарекский район | Muborak tumani | Муборак тумани | Mubarek district |
| `nishon` | район | Нишанский район | Nişon tumani | Нишон тумани | Nishon district |
| `qamashi` | район | Камашинский район | Qamaşi tumani | Қамаши тумани | Kamashi district |
| `qarshi` | район | Каршинский район | Qarşi tumani | Қарши тумани | Karshi district |
| `shahrisabz` | район | Шахрисабзский район | Şahrisabz tumani | Шаҳрисабз тумани | Shakhrisabz district |
| `yakkabog` | район | Яккабагский район | Yakkaboğ tumani | Яккабоғ тумани | Yakkabag district |

### Навоийская область — районов: 8, городов: 3

| Код | Тип | Русский | Oʻzbekcha (lotin) | Ўзбекча (кирилл) | English |
|---|---|---|---|---|---|
| `gozgon_city` | город | город Газган | Ğozğon şahri | Ғозғон шаҳри | Gazgan city |
| `navoiy_city` | город | город Навои | Navoiy şahri | Навоий шаҳри | Navoi city |
| `zarafshon_city` | город | город Зарафшан | Zarafşon şahri | Зарафшон шаҳри | Zarafshan city |
| `karmana` | район | Карманинский район | Karmana tumani | Кармана тумани | Karmana district |
| `konimex` | район | Канимехский район | Konimex tumani | Конимех тумани | Kanimekh district |
| `navbahor` | район | Навбахорский район | Navbahor tumani | Навбаҳор тумани | Navbahor district |
| `nurota` | район | Нуратинский район | Nurota tumani | Нурота тумани | Nurota district |
| `qiziltepa` | район | Кызылтепинский район | Qiziltepa tumani | Қизилтепа тумани | Kyzyltepa district |
| `tomdi` | район | Тамдынский район | Tomdi tumani | Томди тумани | Tomdy district |
| `uchquduq` | район | Учкудукский район | Uçquduq tumani | Учқудуқ тумани | Uchkuduk district |
| `xatirchi` | район | Хатырчинский район | Xatirçi tumani | Хатирчи тумани | Khatyrchi district |

### Наманганская область — районов: 13, городов: 1

| Код | Тип | Русский | Oʻzbekcha (lotin) | Ўзбекча (кирилл) | English |
|---|---|---|---|---|---|
| `namangan_city` | город | город Наманган | Namangan şahri | Наманган шаҳри | Namangan city |
| `chortoq` | район | Чартакский район | Çortoq tumani | Чортоқ тумани | Chartak district |
| `chust` | район | Чустский район | Çust tumani | Чуст тумани | Chust district |
| `davlatobod` | район в составе города | Давлатабадский район (г. Наманган) | Davlatobod tumani (Namangan şahri) | Давлатобод тумани (Наманган шаҳри) | Davlatabad district (Namangan city) |
| `kosonsoy` | район | Касансайский район | Kosonsoy tumani | Косонсой тумани | Kasansay district |
| `mingbuloq` | район | Мингбулакский район | Mingbuloq tumani | Мингбулоқ тумани | Mingbulak district |
| `namangan` | район | Наманганский район | Namangan tumani | Наманган тумани | Namangan district |
| `norin` | район | Нарынский район | Norin tumani | Норин тумани | Naryn district |
| `pop` | район | Папский район | Pop tumani | Поп тумани | Pop district |
| `toraqorgon` | район | Туракурганский район | Töraqörğon tumani | Тўрақўрғон тумани | Turakurgan district |
| `uchqorgon` | район | Учкурганский район | Uçqörğon tumani | Учқўрғон тумани | Uchkurgan district |
| `uychi` | район | Уйчинский район | Uyçi tumani | Уйчи тумани | Uychi district |
| `yangi_namangan` | район в составе города | Янги Наманганский район (г. Наманган) | Yangi Namangan tumani (Namangan şahri) | Янги Наманган тумани (Наманган шаҳри) | Yangi Namangan district (Namangan city) |
| `yangiqorgon` | район | Янгикурганский район | Yangiqörğon tumani | Янгиқўрғон тумани | Yangikurgan district |

### Самаркандская область — районов: 14, городов: 2

| Код | Тип | Русский | Oʻzbekcha (lotin) | Ўзбекча (кирилл) | English |
|---|---|---|---|---|---|
| `kattaqorgon_city` | город | город Каттакурган | Kattaqörğon şahri | Каттақўрғон шаҳри | Kattaqo'rg'on city |
| `samarqand_city` | город | город Самарканд | Samarqand şahri | Самарқанд шаҳри | Samarkand city |
| `bulungur` | район | Булунгурский район | Bulunğur tumani | Булунғур тумани | Bulungur district |
| `ishtixon` | район | Иштыханский район | Iştixon tumani | Иштихон тумани | Ishtykhan district |
| `jomboy` | район | Джамбайский район | Jomboy tumani | Жомбой тумани | Jomboy district |
| `kattaqorgon` | район | Каттакурганский район | Kattaqörğon tumani | Каттақўрғон тумани | Kattakurgan district |
| `narpay` | район | Нарпайский район | Narpay tumani | Нарпай тумани | Narpai district |
| `nurobod` | район | Нурабадский район | Nurobod tumani | Нуробод тумани | Nurabad district |
| `oqdaryo` | район | Акдарьинский район | Oqdaryo tumani | Оқдарё тумани | Akdarya district |
| `pastdargom` | район | Пастдаргомский район | Pastdarğom tumani | Пастдарғом тумани | Pastdargom district |
| `paxtachi` | район | Пахтачийский район | Paxtaçi tumani | Пахтачи тумани | Pakhtachi district |
| `payariq` | район | Пайарыкский район | Payariq tumani | Паяриқ тумани | Payaryk district |
| `qoshrabot` | район | Кошрабадский район | Qöşrabot tumani | Қўшработ тумани | Koshrabad district |
| `samarqand` | район | Самаркандский район | Samarqand tumani | Самарқанд тумани | Samarkand district |
| `toyloq` | район | Тайлякский район | Toyloq tumani | Тойлоқ тумани | Tailak district |
| `urgut` | район | Ургутский район | Urgut tumani | Ургут тумани | Urgut district |

### Сурхандарьинская область — районов: 14, городов: 1

| Код | Тип | Русский | Oʻzbekcha (lotin) | Ўзбекча (кирилл) | English |
|---|---|---|---|---|---|
| `termiz_city` | город | город Термез | Termiz şahri | Термиз шаҳри | Termiz city |
| `angor` | район | Ангорский район | Angor tumani | Ангор тумани | Angor district |
| `bandixon` | район | Бандихонский район | Bandixon tumani | Бандихон тумани | Bandykhan district |
| `boysun` | район | Байсунский район | Boysun tumani | Бойсун тумани | Baysun district |
| `denov` | район | Денауский район | Denov tumani | Денов тумани | Denau district |
| `jarqorgon` | район | Джаркурганский район | Jarqörğon tumani | Жарқўрғон тумани | Jarkurgan district |
| `muzrabot` | район | Музрабадский район | Muzrabot tumani | Музработ тумани | Muzrabad district |
| `oltinsoy` | район | Алтынсайский район | Oltinsoy tumani | Олтинсой тумани | Altynsay district |
| `qiziriq` | район | Кизирикский район | Qiziriq tumani | Қизириқ тумани | Kizirik district |
| `qumqorgon` | район | Кумкурганский район | Qumqörğon tumani | Қумқўрғон тумани | Kumkurgan district |
| `sariosiyo` | район | Сариасийский район | Sariosiyo tumani | Сариосиё тумани | Sariosia district |
| `sherobod` | район | Шерабадский район | Şerobod tumani | Шеробод тумани | Sherabad district |
| `shorchi` | район | Шурчинский район | Şörçi tumani | Шўрчи тумани | Shurchi district |
| `termiz` | район | Термезский район | Termiz tumani | Термиз тумани | Termiz district |
| `uzun` | район | Узунский район | Uzun tumani | Узун тумани | Uzun district |

### Сырдарьинская область — районов: 8, городов: 3

| Код | Тип | Русский | Oʻzbekcha (lotin) | Ўзбекча (кирилл) | English |
|---|---|---|---|---|---|
| `guliston_city` | город | город Гулистан | Guliston şahri | Гулистон шаҳри | Gulistan city |
| `shirin_city` | город | город Ширин | Şirin şahri | Ширин шаҳри | Shirin city |
| `yangiyer_city` | город | город Янгиер | Yangiyer şahri | Янгийер шаҳри | Yangier city |
| `boyovut` | район | Баяутский район | Boyovut tumani | Боёвут тумани | Bayaut district |
| `guliston` | район | Гулистанский район | Guliston tumani | Гулистон тумани | Gulistan district |
| `mirzaobod` | район | Мирзаабадский район | Mirzaobod tumani | Мирзаобод тумани | Mirzaabad district |
| `oqoltin` | район | Акалтынский район | Oqoltin tumani | Оқолтин тумани | Akaltyn district |
| `sardoba` | район | Сардобский район | Sardoba tumani | Сардоба тумани | Sardoba district |
| `sayxunobod` | район | Сайхунабадский район | Sayxunobod tumani | Сайхунобод тумани | Saykhunabad district |
| `sirdaryo` | район | Сырдарьинский район | Sirdaryo tumani | Сирдарё тумани | Syrdarya district |
| `xovos` | район | Хавасский район | Xovos tumani | Ховос тумани | Khovos district |

### Ферганская область — районов: 15, городов: 4

| Код | Тип | Русский | Oʻzbekcha (lotin) | Ўзбекча (кирилл) | English |
|---|---|---|---|---|---|
| `fargona_city` | город | город Фергана | Farğona şahri | Фарғона шаҳри | Fergana city |
| `margilon_city` | город | город Маргилан | Marğilon şahri | Марғилон шаҳри | Margilan city |
| `qoqon_city` | город | город Коканд | Qöqon şahri | Қўқон шаҳри | Kokand city |
| `quvasoy_city` | город | город Кувасай | Quvasoy şahri | Қувасой шаҳри | Kuvasay city |
| `bagdod` | район | Багдадский район | Bağdod tumani | Бағдод тумани | Baghdad district |
| `beshariq` | район | Бешарыкский район | Beşariq tumani | Бешариқ тумани | Besharik district |
| `buvayda` | район | Бувайдинский район | Buvayda tumani | Бувайда тумани | Buvayda district |
| `dangara` | район | Дангаринский район | Danğara tumani | Данғара тумани | Dangara district |
| `fargona` | район | Ферганский район | Farğona tumani | Фарғона тумани | Fergana district |
| `furqat` | район | Фуркатский район | Furqat tumani | Фурқат тумани | Furkat district |
| `oltiariq` | район | Алтыарыкский район | Oltiariq tumani | Олтиариқ тумани | Altyaryk district |
| `ozbekiston` | район | Узбекистанский район | Özbekiston tumani | Ўзбекистон тумани | Uzbekistan district |
| `qoshtepa` | район | Куштепинский район | Qöştepa tumani | Қўштепа тумани | Kushtepa district |
| `quva` | район | Кувинский район | Quva tumani | Қува тумани | Kuva district |
| `rishton` | район | Риштанский район | Rişton tumani | Риштон тумани | Rishtan district |
| `sox` | район | Сохский район | Söx tumani | Сўх тумани | Sokh district |
| `toshloq` | район | Ташлакский район | Toşloq tumani | Тошлоқ тумани | Tashlak district |
| `uchkoprik` | район | Учкуприкский район | Uçköprik tumani | Учкўприк тумани | Uchkuprik district |
| `yozyovon` | район | Язъяванский район | Yozyovon tumani | Ёзёвон тумани | Yazyavan district |

### Хорезмская область — районов: 11, городов: 2

| Код | Тип | Русский | Oʻzbekcha (lotin) | Ўзбекча (кирилл) | English |
|---|---|---|---|---|---|
| `urganch_city` | город | город Ургенч | Urganç şahri | Урганч шаҳри | Urgench city |
| `xiva_city` | город | город Хива | Xiva şahri | Хива шаҳри | Khiva city |
| `bogot` | район | Багатский район | Boğot tumani | Боғот тумани | Bagat district |
| `gurlan` | район | Гурленский район | Gurlan tumani | Гурлан тумани | Gurlan district |
| `qoshkopir` | район | Кошкупырский район | Qöşköpir tumani | Қўшкўпир тумани | Kushkupyr district |
| `shovot` | район | Шаватский район | Şovot tumani | Шовот тумани | Shavat district |
| `tuproqqala` | район | Тупроккалинский район | Tuproqqalʼa tumani | Тупроққалъа тумани | Tuprakkala district |
| `urganch` | район | Ургенчский район | Urganç tumani | Урганч тумани | Urgench district |
| `hazorasp` | район | Хазараспский район | Hazorasp tumani | Ҳазорасп тумани | Khazarasp district |
| `xiva` | район | Хивинский район | Xiva tumani | Хива тумани | Khiva district |
| `xonqa` | район | Ханкинский район | Xonqa tumani | Хонқа тумани | Khanka district |
| `yangiariq` | район | Янгиарыкский район | Yangiariq tumani | Янгиариқ тумани | Yangiaryk district |
| `yangibozor` | район | Янгибазарский район | Yangibozor tumani | Янгибозор тумани | Yangibazar district |

### Республика Каракалпакстан — районов: 16, городов: 1

| Код | Тип | Русский | Oʻzbekcha (lotin) | Ўзбекча (кирилл) | English |
|---|---|---|---|---|---|
| `nukus_city` | город | город Нукус | Nukus şahri | Нукус шаҳри | Nukus city |
| `amudaryo` | район | Амударьинский район | Amudaryo tumani | Амударё тумани | Amudarya district |
| `beruniy` | район | Берунийский район | Beruniy tumani | Беруний тумани | Beruniy district |
| `bozatov` | район | Бозатауский район | Bözatov tumani | Бўзатов тумани | Bozatau district |
| `chimboy` | район | Чимбайский район | Çimboy tumani | Чимбой тумани | Chimbay district |
| `ellikqala` | район | Элликкалинский район | Ellikqalʼa tumani | Элликқалъа тумани | Ellikkala district |
| `kegeyli` | район | Кегейлийский район | Kegeyli tumani | Кегейли тумани | Kegeyli district |
| `moynoq` | район | Муйнакский район | Möynoq tumani | Мўйноқ тумани | Muynak district |
| `nukus` | район | Нукусский район | Nukus tumani | Нукус тумани | Nukus district |
| `qonlikol` | район | Канлыкульский район | Qonliköl tumani | Қонликўл тумани | Kanlykul district |
| `qongirot` | район | Кунградский район | Qönğirot tumani | Қўнғирот тумани | Kungrad district |
| `qoraozak` | район | Караузякский район | Qoraözak tumani | Қораўзак тумани | Karauzak district |
| `shumanay` | район | Шуманайский район | Şumanay tumani | Шуманай тумани | Shumanai district |
| `taxiatosh` | район | Тахиаташский район | Taxiatoş tumani | Тахиатош тумани | Takhiatash district |
| `taxtakopir` | район | Тахтакупырский район | Taxtaköpir tumani | Тахтакўпир тумани | Takhtakupyr district |
| `tortkol` | район | Турткульский район | Törtköl tumani | Тўрткўл тумани | Turtkul district |
| `xojayli` | район | Ходжейлийский район | Xöjayli tumani | Хўжайли тумани | Khojeyli district |

# Огляд джерел

## Версія 2, 7 грудня 2026 року

Реєстр містить 103 джерела. Кожне джерело в `data/sources.json` перелічує плагіни збору в полі `collect`. Нові джерела цієї версії: API [Devpost](https://devpost.com/hackathons), [MLH](https://mlh.io/) і [Hack Club](https://hackclub.com/), змагання [Codeforces](https://codeforces.com/contests), [CodeChef](https://www.codechef.com/contests) і [AtCoder](https://atcoder.jp/contests/), повний каталог курсів [Prometheus](https://prometheus.org.ua/) через Open edX і [IT-календар DOU](https://dou.ua/calendar/). Записи «Hack Club calendar» замінено плагіном API.

Відомі обмеження останнього запуску: МОН і Черкаський ІППО не мають доступного індексу оголошень, сайт КАІ забороняє збір у `robots.txt`, а джерела YouTube вимкнено без ключа API. Актуальний стан кожного джерела видно на сторінці `/sources` і в підсумку щоденного запуску GitHub Actions.

## Початкове дослідження, 2 грудня 2026 року

Після розширення каталогу чинний перелік і результати перевірок фіксуються в `data/sources.json` і `public/catalog.json`. Додані [шкільні курси ВШО](https://lms.e-school.net.ua/), [олімпіади «На Урок»](https://naurok.com.ua/olimpiada), [розклад КНУ](https://csc.knu.ua/media/filer_public/c7/e5/c7e5a8f0-87e2-4b05-a8ab-e9485698dcfd/plan_fknk_2026_2027_final.pdf), [портал Острозької академії](https://olimp.oa.edu.ua/?lang=uk), [Дія.Освіта](https://osvita.diia.gov.ua/courses) та [відкриті курси Harvard CS50](https://cs50.harvard.edu/scratch/courses/). Таблиця нижче зберігає дані початкового дослідження.

Реєстр містить 87 джерел. Автоматичний збір налаштовано для 61 із них, у тому числі чотирьох джерел YouTube, які можуть потребувати ключа. До каталогу додані [зимова серія «Всеосвіти»](https://vseosvita.ua/olympiad/s61), [AtCoder](https://atcoder.jp/contests/), [University of Waterloo](https://cemc.uwaterloo.ca/contests), [конкурси Happy Paw](https://happypaw.ua/ua/bioethics/contests) і [змагання з календаря НЕНЦ](https://nenc.gov.ua/?page_id=32644). Також підключено офіційні сторінки Коцюбинської громади й Кривого Рогу. У [вхідному JSON](../data/sources.json) є назви, URL і типи. Фактичні результати останнього автоматизованого запуску зберігаються у [знімку каталогу](../public/catalog.json), на сторінці `/sources` доступні стани й кількість записів. [Кандидати](../data/candidates.json) проходять ручну перевірку перед публікацією.

| Стан | Джерела та рішення |
| --- | --- |
| Адаптери | МАН, НЕНЦ, National Space Society, Prometheus, Олімпіс, CodeAI, UOI, Бобер. HTML-парсери вузько прив’язані до публічних сторінок і сезону. НЕНЦ має окремий обробник PDF-регламенту. |
| Редакційні записи | Teens in AI, UPSHIFT, Technovation, FLEX, Ukraine Global Scholars, «Кенгуру», inGENium. Перевірені характеристики додаються вручну. За відсутності підтвердження статус набору лишається невизначеним. |
| Переглянуті для розширення | МОН, освітній холдинг А+, GENIUS, КПІ, КАІ, КНУ, На Урок, Всеосвіта, FIRST LEGO League, WRO, Erasmus+, House of Europe, Український молодіжний фонд, UNESCO IBE, Girls Who Code, ESA Education, Science Buddies, UNICEF Україна, EdEra. |
| Виправлені адреси | Для inGENium підтверджено `ingenium.org.ua`. Схожа адреса `ingenium.com.ua` належить сервісу ремонту техніки. Для UGS підтверджено `ugs.foundation`. Для FLEX підтверджено чинну адресу `discoverflexglobal.org`. |
| Поза реєстром | Інструмент перегляду не повернув достатнього вмісту для перевірки Cisco Academy, Дія.Освіта, Khan Academy і низки додаткових кандидатів. Це результат конкретного огляду, а доступність цих сайтів може відрізнятися у звичайному браузері. |

Дати, джерела, вимоги та посилання ведуться на рівні кожної можливості в [редакційному файлі](../data/editorial.json). Приклади перевірки сезонів і критеріїв наведені на офіційних сторінках [НЕНЦ](https://nenc.gov.ua/?page_id=52674), [МАН](https://man.gov.ua/contests/vseukrayinsskij-konkurs-ekopoglyad), [NSS](https://isdc.nss.org/nss-space-settlement-contest/), [«Олімпіс»](https://www.olimpis.com.ua/ua/konkurs-z-ukrainskoi-movi/dati-konkursu) та [UGS](https://ugs.foundation/applying-to-ugs/).

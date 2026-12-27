# FL Studio 2026 RU

Русификация FL Studio 2026 (Producer Edition) для **изучения программы**:
русский интерфейс + глоссарий + тренажёр самопроверки + тумблер «RU/EN»
по горячей клавише.

> **Для тестировщиков:** готовый языковой пакет лежит в
> [Releases](https://github.com/tochnosashaa/fl-studio-2026-ru/releases/latest),
> пошаговая инструкция — в [`docs/QUICKSTART.md`](docs/QUICKSTART.md).
> Нужна своя лицензионная установка FL Studio 2026.

> Проект открыт для соавторов. Мы не распространяем файлы Image-Line:
> в репозитории только наш код, словари и переводы, а в Releases — собранный
> из нашего словаря языковой пакет `.moe`.

---

## Статус

| Блок | Состояние |
| --- | --- |
| Формат `.moe` | ✅ вскрыт: MO + XOR с 2048-байтным ключом |
| Расшифровка/сборка пакетов | ✅ `tools/moe_codec.py`, `moe_pack.py`, `moe_unpack.py` |
| Русский пакет в FL Studio | ✅ загружается, интерфейс на русском |
| Тумблер RU/EN | ✅ `tools/toggle.py` (swap пакетов + перезапуск) |
| Словарь сообщений | ✅ 10 269 из 14 567 (70.5%), главный экран проверен в тестовой копии |
| Ручной ретрай и чистка | ✅ `tools/repair_hard.py`, `finalize_api.py --apply --force` |
| Перевод DFM-диалогов | 🔬 инструменты готовы (`extract.py`, `apply.py`) |
| Правка `FLEngine_x64.dll` | ❌ блокируется проверкой целостности `FL64.exe` |

Скриншот главного экрана из тестовой копии: [`docs/screenshots/main_ru.png`](docs/screenshots/main_ru.png).

Подробности реверса: [`docs/FINDINGS.md`](docs/FINDINGS.md), процесс перевода:
[`docs/TRANSLATION_WORKFLOW.md`](docs/TRANSLATION_WORKFLOW.md), инструкция для
тестировщика: [`docs/QUICKSTART.md`](docs/QUICKSTART.md).

---

## Как это устроено

```
System\Languages\<code>.moe =
    [00 01 00 00] [256 байт фикс.] [MO XOR KEY(2048)] [00]
```

FL Studio расшифровывает пакет при старте и отдаёт обычный gettext-MO
своему слою перевода. Мы собираем такой же контейнер из словаря:

```
English msgid  ->  русский текст  ->  MO  ->  XOR  ->  .moe
```

Непереведённые строки остаются английскими (msgstr = msgid), поэтому
перевод можно наращивать постепенно.

---

## Структура

```
fl-studio-2026-ru/
├── docs/
│   ├── FINDINGS.md            # результаты реверс-инжиниринга
│   ├── QUICKSTART.md          # установка и тестирование для друга
│   ├── TRANSLATION_WORKFLOW.md# как переводился корпус
│   └── screenshots/main_ru.png
├── glossary/terms_ru_en.json  # глоссарий терминов FL (EN/RU + пояснения)
├── tools/
│   ├── moe_codec.py           # формат .moe: MO + ключ
│   ├── moe_pack.py            # сборка .moe из словаря
│   ├── moe_unpack.py          # расшифровка .moe -> .mo, статистика
│   ├── mo_dump.py             # дамп расшифрованного MO из памяти FL
│   ├── install_moe.py         # установка пакетов в FL (UAC, бэкап, ACL)
│   ├── toggle.py              # глобальный хоткей RU/EN
│   ├── setup_startup.py       # автозагрузка переключателя при входе в Windows
│   ├── api_translate_run.py   # пакетный прогон перевода через API
│   ├── finalize_api.py        # валидация и мердж переводов
│   ├── repair_hard.py         # авто/ручные исправления hard-fail строк
│   ├── merge_manual_extras.py # ручные ключи для вкладок и контролов
│   ├── validate.py            # проверки placeholder'ов, `&`, `|`, терминов
│   ├── make_batches.py        # нарезка каталога на чанки
│   ├── make_retry_queue.py    # очередь ретрая спорных строк
│   ├── dfm.py                 # парсер/сборщик DFM-форм Delphi
│   ├── pe_res.py              # чтение/замена PE-ресурсов
│   ├── extract.py             # выгрузка строк интерфейса в JSON
│   ├── apply.py               # сборка пропатченной FLEngine_x64.dll
│   └── quiz.py                # тренажёр терминов
└── translations/
    ├── messages_ru.json       # ОСНОВНОЙ словарь: msgid -> русский
    ├── messages_en.json       # пустой словарь для EN-пакета
    ├── manual_extra_ru.json   # ручные добавки к словарю
    ├── batches/api/           # сырые результаты API (548 чанков)
    ├── batches/api_fixes.json # исправления проблемных строк
    ├── batches/api_review.json# отчёт валидации
    └── ui_ru.json             # словарь строк DFM-диалогов
```

Зависимости: **Python 3.10+**, только стандартная библиотека.

---

## Быстрый старт для тестировщика

Самый простой путь — скачать архив из
[Releases](https://github.com/tochnosashaa/fl-studio-2026-ru/releases/latest)
и следовать [`docs/QUICKSTART.md`](docs/QUICKSTART.md). Кратко:

```powershell
# из распакованного архива с ru.moe, en.moe, install_moe.py и setup_startup.py
python install_moe.py --moe ru.moe --en en.moe
# затем в FL Studio: Options -> General settings -> Language -> German
# (пакеты лежат в слоте de; стартует английский пакет, поэтому интерфейс
#  остаётся английским, а не немецким), перезапустить FL Studio

# запустить переключатель и добавить его в автозагрузку Windows
python setup_startup.py --start
```

После этого **Ctrl+Alt+Shift+L** переключает RU/EN (в репозитории —
`python tools/setup_startup.py --start` или `python tools/toggle.py`).
Хоткей работает, только пока запущен `toggle.py`. Разовое переключение без
хоткея: `python toggle.py --switch-once`. Тренажёр терминов:
`python tools/quiz.py`.

---

## Быстрый старт: сборка из исходников

```powershell
# 0. Нужна своя установка FL Studio 2026 и Python 3.10+.
#    research/de_plain.mo и research/moe_key.bin в git не входят.

# 1. Один раз получить research/de_plain.mo из своей установки:
#    запустить FL Studio, выбрать Options -> General settings -> Language -> German,
#    перезапустить FL Studio и оставить её открытой, затем:
python tools/mo_dump.py --out research/de_plain.mo

# 2. Собрать русский и английский пакеты
python tools/moe_pack.py `
  --base-moe "C:\Program Files\Image-Line\FL Studio 2026\System\Languages\de.moe" `
  --base-mo  research/de_plain.mo `
  --dict     translations/messages_ru.json `
  --save-key research/moe_key.bin `
  --out      build/ru.moe

python tools/moe_pack.py --key research/moe_key.bin `
  --base-mo research/de_plain.mo `
  --dict translations/messages_en.json --out build/en.moe

# 3. Установить (UAC, бэкап de.moe.orig, ACL для тумблера).
#    По умолчанию стартует английский пакет; --start ru включит русский сразу.
python tools/install_moe.py --moe build/ru.moe --en build/en.moe

# 4. FL Studio -> Options -> General settings -> Language -> German
#    (пакеты лежат в слоте de; интерфейс остаётся английским), перезапустить

# 5. Переключатель RU/EN по хоткею Ctrl+Alt+Shift+L + автозагрузка
python tools/setup_startup.py --start
#    или вручную в консоли: python tools/toggle.py

# 6. Тренажёр терминов
python tools/quiz.py
```

### Как получить `research/de_plain.mo`

1. Переключить FL Studio на официальный немецкий язык (German) и перезапустить.
2. При запущенной FL Studio выполнить `python tools/mo_dump.py --out research/de_plain.mo`.
3. Скрипт найдёт в памяти расшифрованный MO по сигнатуре и сохранит его.

`research/moe_key.bin`, `research/de_plain.mo`, `build/` и бэкапы словаря в git
не попадают (см. `.gitignore`).

---

## Как переводить

1. Открыть `translations/messages_ru.json`:
   `"File": "Файл"`, ключ — **точная** английская строка из каталога.
2. Добавить строку в `translations/manual_extra_ru.json` или прямо в словарь.
3. Пересобрать `ru.moe` (команда выше) и установить.
4. Проверить в FL Studio.

Правила:
* `&` перед буквой — горячая клавиша меню, сохраняйте её.
* `%d`, `%s`, `%%` — подстановки, не удаляйте и не переставляйте.
* Названия плагинов и аббревиатуры (MIDI, EQ, LFO, BPM, WAV) не переводим.
* Термины из `glossary/terms_ru_en.json` переводим единообразно.

Список того, что ещё не переведено, можно получить так:

```powershell
python tools/moe_unpack.py --moe build/ru.moe --key research/moe_key.bin --stats
```

---

## Участие

* **Тестировщики** — Issues со скриншотами и шагами воспроизведения.
* **Переводчики** — `translations/messages_ru.json`, `manual_extra_ru.json`, `glossary/`.
* **Реверс-инженеры** — `docs/FINDINGS.md`, `tools/moe_*`.
* **Разработчики** — `tools/` (DFM, PE, UI, переводческий пайплайн).

Ветки: `main` — стабильное, `feat/...` — фичи, PR с описанием проверки.

---

## Правовая оговорка

Проект **не содержит** исполняемых файлов FL Studio, обходов лицензирования или
«кряков». Мы переводим строки, права на которые принадлежат Image-Line,
исключительно для личного использования владельцем лицензии. Готовый `.moe` в
Releases — это собранный из нашего словаря языковой пакет, а не файл
установки FL Studio. Image-Line не выпускает официальный русский перевод; все
риски использования неофициальной локализации — на пользователе.

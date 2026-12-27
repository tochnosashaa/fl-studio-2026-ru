# Быстрый старт для тестировщика

Нужна **своя лицензионная установка FL Studio 2026** (проверялось на Producer
Edition, 64-bit). Проект не содержит исполняемых файлов FL Studio, кряков или
обходов лицензии — только языковой пакет.

> Перед установкой закройте FL Studio. Пакет меняет только файлы в
> `System\Languages`; проекты, плагины и настройки FL Studio не затрагиваются.

## Вариант 1. Готовый пакет из Releases (для теста)

1. Скачайте `fl-studio-2026-ru-0.1.1-test.zip` со страницы
   [Releases](https://github.com/tochnosashaa/fl-studio-2026-ru/releases/latest)
   и распакуйте в постоянную папку.
2. В этой папке откройте PowerShell и выполните (нужен Python 3.10+):

   ```powershell
   python install_moe.py --moe ru.moe --en en.moe
   ```

   Скрипт запросит права администратора, один раз сохранит оригинальный
   `de.moe` как `de.moe.orig`, положит русский и английский пакеты в слот `de`
   (`de.moe.ru`, `de.moe.en`) и включит **английский** пакет. Также он выдаёт
   вашей учётной записи права на запись в папку `Languages`, чтобы тумблер
   RU/EN работал без UAC.

   Нужен сразу русский интерфейс — добавьте `--start ru`.

3. Запустите FL Studio и выберите:
   **Options → General settings → Language → German**, затем перезапустите
   FL Studio.

   **Это не ошибка:** в FL нет отдельного русского слота, поэтому пакеты живут
   в слоте `de` (German). При установке по умолчанию в нём лежит английский
   пакет, поэтому интерфейс остаётся **английским**, а не немецким. Выбирать
   в настройках FL язык English не нужно — иначе слот `de` перестанет
   загружаться и хоткей не будет менять язык.

4. Запустите переключатель RU/EN (см. ниже) и нажмите **Ctrl+Alt+Shift+L**.

## Переключение RU/EN

Хоткей работает, только пока запущен `toggle.py`. Два способа:

```powershell
# Способ А: запустить в фоне сейчас и добавить в автозагрузку Windows
python setup_startup.py --start

# Способ Б: запускать вручную в консоли (окно должно оставаться открытым)
python toggle.py
```

В репозитории эти файлы лежат в `tools/`:
`python tools/setup_startup.py --start` или `python tools/toggle.py`.

После нажатия **Ctrl+Alt+Shift+L** пакет переключается, появляется окно с
вопросом «Перезапустить FL Studio?». Нажмите «Да» (несохранённые изменения
будут потеряны) или «Нет» — тогда новый язык применится при следующем запуске.
Убрать из автозагрузки: `python setup_startup.py --remove`.

Разовое переключение без хоткея:

```powershell
python toggle.py --switch-once
```

### Если что-то не так

* **Видишь немецкий интерфейс:** установка не применилась либо в
  `System\Languages\de.moe` лежит оригинальный немецкий файл (~901 КБ).
  Запустите `install_moe.py` заново; в папке должны быть `de.moe.orig`,
  `de.moe.ru`, `de.moe.en`, а `de.moe` — размером ~0,93 МБ (EN) или ~1,19 МБ (RU).
* **Хоткей не реагирует:** не запущен `toggle.py`. Выполните
  `python setup_startup.py --start` (в архиве) или
  `python tools/setup_startup.py --start` (в репозитории).
* **Хоткей меняет файл, но язык в FL не меняется:** в настройках FL выбран
  язык English вместо German. Выберите German и перезапустите FL Studio.
* **«Не удалось занять горячую клавишу»:** переключатель уже запущен или
  клавишу заняла другая программа; укажите другую, например
  `python toggle.py --hotkey ctrl+alt+r`.

### Установка вручную (без Python)

1. Закройте FL Studio.
2. В `C:\Program Files\Image-Line\FL Studio 2026\System\Languages\` сделайте
   копию оригинального `de.moe` → `de.moe.orig` (если её ещё нет).
3. Скопируйте `ru.moe` из архива в `de.moe.ru`, а `en.moe` — в `de.moe.en`.
4. Чтобы включить английский, скопируйте `en.moe` в `de.moe` (с заменой);
   чтобы включить русский — скопируйте `ru.moe` в `de.moe` (с заменой).
5. Запустите FL Studio, убедитесь, что выбран **Options → General settings →
   Language → German** (если интерфейс английский — значит загружен `en.moe`
   в слоте `de`, всё правильно), перезапустите.

При ручной установке хоткей без Python недоступен — язык меняется копированием
файлов.

## Как удалить или откатить

1. Закройте FL Studio.
2. Если в `System\Languages` есть `de.moe.orig`, скопируйте его обратно в
   `de.moe`.
3. Удалите `de.moe.ru`, `de.moe.en` и `de.moe.orig` (если больше не нужны).
4. Автозагрузку уберите командой `python setup_startup.py --remove` (в архиве)
   или `python tools/setup_startup.py --remove` (в репозитории).
5. Запустите FL Studio и при необходимости снова выберите немецкий язык.

## Вариант 2. Сборка из исходников

Если не хотите скачивать готовый `.moe`, пакет можно собрать самостоятельно
из словаря репозитория — подробности в корневом `README.md`, раздел
«Быстрый старт: сборка из исходников». Кратко:

```powershell
# 1. Один раз: при запущенном FL Studio с официальным немецким языком
python tools/mo_dump.py --out research/de_plain.mo

# 2. Собрать пакеты
python tools/moe_pack.py `
  --base-moe "C:\Program Files\Image-Line\FL Studio 2026\System\Languages\de.moe" `
  --base-mo research/de_plain.mo `
  --dict translations/messages_ru.json `
  --save-key research/moe_key.bin `
  --out build/ru.moe

python tools/moe_pack.py --key research/moe_key.bin `
  --base-mo research/de_plain.mo `
  --dict translations/messages_en.json --out build/en.moe

# 3. Установить (по умолчанию стартует с английского)
python tools/install_moe.py --moe build/ru.moe --en build/en.moe

# 4. Автозагрузка переключателя
python tools/setup_startup.py --start
```

## Что полезно проверить

* главное меню, тулбар и браузер;
* Channel Rack, Piano Roll, Playlist, Mixer;
* окна плагинов и настройки (`Options → Settings`);
* диалоги сохранения/экспорта и сообщения об ошибках;
* обрезанные или налезающие друг на друга русские надписи;
* горячие клавиши и подсказки.

О найденных проблемах пишите в
[Issues](https://github.com/tochnosashaa/fl-studio-2026-ru/issues): приложите
скриншот, что вы делали и какой текст ожидали. Для правок перевода можно
открыть PR с изменениями в `translations/messages_ru.json`.

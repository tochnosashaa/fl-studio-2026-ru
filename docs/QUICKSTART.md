# Быстрый старт для тестировщика

Нужна **своя лицензионная установка FL Studio 2026** (проверялось на Producer
Edition, 64-bit). Проект не содержит исполняемых файлов FL Studio, кряков или
обходов лицензии — только языковой пакет.

> Перед установкой закройте FL Studio. Пакет меняет только файлы в
> `System\Languages`; проекты, плагины и настройки FL Studio не затрагиваются.

## Вариант 1. Готовый пакет из Releases (для теста)

1. Скачайте `fl-studio-2026-ru-0.1.0-test.zip` со страницы
   [Releases](https://github.com/tochnosashaa/fl-studio-2026-ru/releases/latest)
   и распакуйте в любую папку.
2. В этой папке откройте PowerShell и выполните (нужен Python 3.10+):

   ```powershell
   python install_moe.py --moe ru.moe --en en.moe
   ```

   Скрипт запросит права администратора, один раз сохранит оригинальный
   `de.moe` как `de.moe.orig`, установит русский пакет в слот `de` и положит
   английский пакет рядом как `de.moe.en`. Также он выдаёт вашей учётной
   записи права на запись в папку `Languages`, чтобы тумблер RU/EN работал без
   UAC.

3. Запустите FL Studio и выберите:
   **Options → General settings → Language → German**.
   Русский пакет лежит в слоте немецкого языка. Перезапустите FL Studio.
4. После перезапуска интерфейс будет на русском. Часть строк (около 30%,
   в основном имена плагинов, пресетов и технические форматы) остаётся на
   английском — это ожидаемо.

### Установка вручную (без Python)

1. Закройте FL Studio.
2. В `C:\Program Files\Image-Line\FL Studio 2026\System\Languages\` сделайте
   копию `de.moe` → `de.moe.orig` (если её ещё нет).
3. Скопируйте `ru.moe` из архива в `System\Languages\de.moe` (с заменой).
4. Скопируйте `en.moe` из архива в `System\Languages\de.moe.en`.
5. Запустите FL Studio, выберите **Options → General settings → Language →
   German**, перезапустите.

При ручной установке тумблер по горячей клавише требует прав администратора
(см. ниже).

## Переключение RU/EN

```powershell
python toggle.py
```

Горячая клавиша **Ctrl+Alt+Shift+L** меняет местами `de.moe` и `de.moe.en`.
FL Studio нужно перезапустить, чтобы язык применился; скрипт предложит сделать
это сам. Для разового переключения:

```powershell
python toggle.py --switch-once
```

## Как удалить или откатить

1. Закройте FL Studio.
2. Если в `System\Languages` есть `de.moe.orig`, скопируйте его обратно в
   `de.moe`; файл `de.moe.en` удалите.
3. Запустите FL Studio и при необходимости снова выберите немецкий язык.

## Вариант 2. Сборка из исходников

Если не хотите скачивать готовый `.moe`, пакет можно собрать самостоятельно
из словаря репозитория — подробности в корневом `README.md`, раздел
«Быстрый старт». Кратко:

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

# 3. Установить
python tools/install_moe.py --moe build/ru.moe --en build/en.moe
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

#!/usr/bin/env python3
"""Deterministic clean-up of hard-failed API translations.

Reads translations/batches/api_review.json and writes msgid -> fixed RU
overrides to translations/batches/api_fixes.json.  Only fixes that pass
validate.validate_item() with zero hard failures are emitted.

Usage:
  python tools/repair_hard.py
  python tools/finalize_api.py --apply
"""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import moe_codec
import validate

BASE = Path(__file__).parent.parent


# Hand-written repairs for cases the automatic rules cannot fix safely.
MANUAL = {
    "Add notes to PR": "Добавить ноты в пиано-ролл",
    "B&ars": "&Такты",
    "Basic additionoutput = a knob + b knob + c knob":
        "Базовое сложение: выход = ручка a + ручка b + ручка c",
    "Create se&quence...": "Создать &секвенцию...",
    "DETERMINISTIC": "ДЕТЕРМИНИРОВАННЫЙ",
    "FILTERING SECTION": "РАЗДЕЛ ФИЛЬТРАЦИИ",
    "March && stay": "Идти && оставаться",
    "March && stop": "Идти && стоп",
    "March && wrap": "Идти && зацикливать",
    "Off (rely on ramping)": "Выкл. (зависит от нарастания)",
    "SAW+SQUARE": "ПИЛА+КВАДРАТ",
    "SPREAD OCT": "РАЗБРОС ОКТАВ",
    "Snap PR notes to scale": "Привязка нот пиано-ролла к гамме",
    "Solid (more contrast)": "Сплошной (больше контраста)",
    "Slice && insert space": "Срез && вставить пробел",
    "plucked damp": "затухание щипка",
    "|Plucked mode": "|Режим щипка",
    "|Punches size (rounded / square)": "|Размер удара (округлый / квадратный)",
    "HQ envelopes": "Огибающие HQ",
    "input envelope follower mapping": "Сопоставление входной следящей огибающей",
    # amp suffix removed -> identical or half-English, translate explicitly
    "&HiHat": "&Хай-хэт",
    "&Humanize": "&Гуманизация",
    "&Key aftertouch": "&Послекасание клавиш",
    "&Kick": "&Кик",
    "&Link to MIDI controller...": "&Связать с MIDI-контроллером...",
    "&Link to controller...": "&Связать с контроллером...",
    "&Link to controllers...": "&Связать с контроллерами...",
    "&Load sample...": "&Загрузить сэмпл...",
    "&Prepare for performance mode": "&Подготовить режим производительности",
    "&Riff machine...": "&Генератор риффов...",
    "&Control creator": "&Создание контроллеров",
    "&Oversample": "&Передискретизация",
    "&Zipped loop package...": "&Архив петли...",
    # glossary-consistent cleanup
    "-Spectrum options": "-Опции спектра",
    "-Spectrum precision": "-Точность спектра",
    "&Channel aftertouch": "&Послекасание канала",
    "Channel aftertouch": "Послекасание канала",
    "&Browser find...": "&Поиск в браузере...",
    "Select from playlist/channel rack": "Выбрать из плейлиста/рэка каналов",
    "|Show mixer track routing in channel rack":
        "|Показать маршрутизацию дорожек микшера в рэке каналов",
    "Use both mouse buttons in step sequencer":
        "Использовать обе кнопки мыши в степ-секвенсоре",
    "|Use both mouse buttons in the step sequencer":
        "|Используйте обе кнопки мыши в степ-секвенсоре",
    "Embed surface preset...": "Встроить пресет поверхности...",
    "Embedd surface preset": "Встроить пресет поверхности",
    "Remove embedded surface preset": "Удалить встроенный пресет поверхности",
    "Save embedded surface preset...": "Сохранить встроенный пресет поверхности...",
    "Trigger live clips": "Запускать клипы в реальном времени",
    "Is device midi out assigned": "Назначено ли устройство MIDI-выхода",
    "&Send to selected channel or focused plugin":
        "&Отправить на выбранный канал или активный плагин",
    "&Send to selected mixer track": "&Послать на выбранную дорожку микшера",
    "&Consolidate playlist selection": "&Консолидировать выделение в плейлисте",
    "&Master mid mode": "&Средний режим мастера",
    "&Pitch bend wheel": "&Колесо высоты тона",
    "&Pitch-correct sample": "&Коррекция высоты тона сэмпла",
    "&Scale highlighting": "&Подсветка лада",
    "Tr&ack separators": "Раз&делители дорожек",
    "To make a |favorite| plugin in the Plugin database, Plugin picker & Plugin list menus, open the plugin and |Add to plugin database (flag as favorite)| from the plugin wrapper menu OR use the |More plugins| option for quick favoriting.":
        "Чтобы сделать плагин |избранным| в базе данных плагинов, меню &Plugin picker и Plugin list, откройте плагин и выберите |Add to plugin database (flag as favorite)| в меню обёртки плагина ИЛИ используйте опцию |More plugins| для быстрого добавления в избранное.",
}

# Second manual pass: high-value UI labels still left in English by the model.
MANUAL_EXTRA = {
    "- \ue5a0nudge\ue5ff": "- \ue5a0сдвиг\ue5ff",
    "-Envelope follower": "-Следящая огибающая",
    "-Eye candy": "-Визуальные эффекты",
    "-Noise gating": "-Подавление шума",
    "-legacy elastique": "-Устаревший elastique",
    "Amp Env Att": "Атака огибающей усиления",
    "Amp Env Dec": "Спад огибающей усиления",
    "Amp Env Rel": "Затухание огибающей усиления",
    "Amp Env Sus": "Удержание огибающей усиления",
    "Amp Follower": "Слежение за амплитудой",
    "Audio CD": "Аудио CD",
    "Audio DVD": "Аудио DVD",
    "Continuous Controller": "Непрерывный контроллер",
    "DAT / Audio DVD": "DAT / Аудио DVD",
    "Declick in": "Подавление щелчков на входе",
    "Declick out": "Подавление щелчков на выходе",
    "Dephased saw": "Сдвинутая по фазе пила",
    "Drum machine": "Драм-машина",
    "Drum pads": "Драм-пэды",
    "EG Amount": "Глубина EG",
    "Echo delay / fat mode": "Задержка эха / жирный режим",
    "Echo feedback": "Обратная связь эха",
    "Echo grains": "Зёрна эха",
    "Email: %s": "Эл. почта: %s",
    "Extreme HQ": "Экстремальный HQ",
    "FL Studio DXi Editor": "Редактор DXi FL Studio",
    "Fake stereo": "Псевдостерео",
    "Fast LP": "Быстрый ФНЧ",
    "Get changed flag ": "Получить флаг изменения ",
    "Get channel midi in port": "Получить MIDI-вход канала",
    "HQ Enhanced": "HQ Улучшенный",
    "High shelf": "Высокочастотная полка",
    "Jap in sen": "Японский ин-сен",
    "Joint stereo": "Совместное стерео",
    "Kick drum": "Бочка",
    "LFO Level": "Уровень LFO",
    "LFO Pulse Width": "Ширина импульса LFO",
    "LFO Skew": "Скос LFO",
    "LFO Speed": "Скорость LFO",
    "LFO Tension": "Натяжение LFO",
    "LP Random": "Случайный ФНЧ",
    "Local EQ": "Локальный эквалайзер",
    "MIDI clock": "MIDI-часы",
    "MTC Quarter Frame": "MTC: четверть кадра",
    "Master pitch (Hz)": "Общая высота тона (Гц)",
    "Max Velocity": "Макс. сила нажатия",
    "Max res": "Макс. резонанс",
    "Maximus / Soundgoodizer homepage": "Сайт Maximus / Soundgoodizer",
    "Mod wheel": "Колесо модуляции",
    "Modulation X-mapped": "Модуляция X: назначено",
    "Modulation Y-mapped": "Модуляция Y: назначено",
    "Mute / solo": "Заглушение / соло",
    "Note Off": "Выключение ноты",
    "Note On ": "Включение ноты ",
    "Note off": "Выключение ноты",
    "Omni - ": "Все каналы - ",
    "Ping pong": "Пинг-понг",
    "Ping pong loop": "Петля пинг-понг",
    "Pitch Bend": "Изгиб высоты тона",
    "Pitch slide": "Скольжение высоты тона",
    "Pluck amount": "Глубина щипка",
    "Pluck shape": "Форма щипка",
    "Poly aftertouch": "Полифоническое послекасание",
    "Post Gain": "Усиление после обработки",
    "Post shift": "Сдвиг после обработки",
    "Pre shift": "Сдвиг до обработки",
    "Quad front": "Фронтальный квадроканал",
    "Quad rear": "Тыловой квадроканал",
    "RM mix": "Смесь кольцевой модуляции",
    "Rand. gate": "Случайный гейт",
    "Random Value": "Случайное значение",
    "Random curve": "Случайная кривая",
    "Random mapping": "Случайное сопоставление",
    "Random portamento": "Случайное портаменто",
    "Reducer Bits": "Разрядность редуктора",
    "Reducer Mix": "Смесь редуктора",
    "Ring Mode Mix": "Смесь кольцевого режима",
    "Ring Mode Rate": "Частота кольцевого режима",
    "Simpler Grid": "Простая сетка",
    "Snare drum": "Малый барабан",
    "Solo dynamic": "Динамическое соло",
    "Solo fixed": "Фиксированное соло",
    "Solo layer": "Соло слоя",
    "Solo selected track(s)": "Соло выбранных дорожек",
    "Solo/unsolo track": "Соло / отмена соло дорожки",
    "Stretch &Pro": "Растяжение &Pro",
    "System Exclusive": "Системный эксклюзив",
    "System Exclusive End": "Конец системного эксклюзива",
    "Time stretcher / pitch shifter": "Растяжение времени / сдвиг высоты тона",
    "Ts. Smooth": "Сглаживание времени",
    "Ts. Time": "Время растяжения",
    "Vanilla all pass": "Обычный всепропускающий фильтр",
    "Vanilla band pass": "Обычный полосовой фильтр",
    "Vanilla band stop": "Обычный режекторный фильтр",
    "Vanilla high pass": "Обычный высокочастотный фильтр",
    "Vanilla high shelf": "Обычная высокочастотная полка",
    "Vanilla low pass": "Обычный низкочастотный фильтр",
    "Vanilla low shelf": "Обычная низкочастотная полка",
    "Vanilla peaking": "Обычный пиковый фильтр",
    "claw machine": "автомат с клешнёй",
    "drum room": "барабанная комната",
    "hi-cut atk": "атака среза ВЧ",
    "hi-cut ctf": "частота среза ВЧ",
    "hi-cut dec": "спад среза ВЧ",
    "mod X": "мод. X",
    "mod Y": "мод. Y",
    "pre mixer": "премикшер",
    "punch in": "запись с наложением",
    "punch out": "выход из записи с наложением",
    "random mapping": "случайное сопоставление",
    "release velocities": "сила отпускания",
    "riff machine": "генератор риффов",
    "slide %s": "скольжение %s",
    "time stretch / pitch shift": "растяжение времени / сдвиг высоты тона",
    "transients + phasiness": "транзиенты + фазовость",
    "waveshaper mix": "смесь волнового шейпера",
    "|Legato, portato, staccato...": "|Легато, портато, стаккато...",
    "|Poly paint": "|Полифоническая кисть",
    "|Pre / post delay": "|Задержка до / после",
    "|SVF Track Amp": "|Отслеживание амплитуды SVF",
    "|Sine shaper": "|Синусоидальный шейпер",
    "|Stereo delay": "|Стереозадержка",
    "|^b^a^^Hard / soft ^H Knee": "|^b^a^^Жёсткое / мягкое ^H колено",
    "|^b^a^^Hard / soft ^L Knee": "|^b^a^^Жёсткое / мягкое ^L колено",
    "|^b^a^^Hard / soft ^M Knee": "|^b^a^^Жёсткое / мягкое ^M колено",
    # single words / short labels
    "&Articulator": "&Артикулятор",
    "&Cel": "&Челеста",
    "&Chorus": "&Хорус",
    "&Perc": "&Перкуссия",
    "&Performance": "&Производительность",
    "&Ping...": "&Пинг...",
    "&Snare": "&Малый барабан",
    "-Glass": "-Стекло",
    "-Motion": "-Движение",
    "-Scale": "-Лад",
    "-Spectrum": "-Спектр",
    "-Vectorscope": "-Вектороскоп",
    "-Windows": "-Окна",
    "Aeolian": "Эолийский",
    "Amber": "Янтарный",
    "Arc": "Дуга",
    "Battery": "Батарея",
    "Cathedral": "Собор",
    "Classic": "Классика",
    "Clock": "Часы",
    "Comb+": "Гребёнка+",
    "Comb-": "Гребёнка-",
    "Comp": "Компрессор",
    "Cowbell": "Ковбелл",
    "Decimator": "Дециматор",
    "Deverb...": "Убрать реверберацию...",
    "Drive": "Драйв",
    "Echoes": "Эхо",
    "Eight": "Восемь",
    "English": "Английский",
    "Enigmatic": "Энигматический",
    "Flat": "Плоский",
    "Freeze": "Заморозка",
    "Generic": "Общий",
    "Germanic": "Германский",
    "Hard/R": "Жёсткий/R",
    "Hi-hat": "Хай-хэт",
    "Humanize": "Гуманизация",
    "L-Size": "Размер L",
    "M&aximize": "&Развернуть",
    "Medium/R": "Средний/R",
    "Mid": "Середина",
    "Multisine": "Мультисинус",
    "Osc.Modifier": "Модификатор OSC",
    "Oscillocope": "Осциллограф",
    "Overdrive": "Овердрайв",
    "Padlock": "Замок",
    "Pedestal": "Пьедестал",
    "Ping-pong": "Пинг-понг",
    "Plucked": "Щипковый",
    "Pre-filter": "Префильтр",
    "Pre-phaser": "Префейзер",
    "Pre-pluck": "Прещипок",
    "Prism": "Призма",
    "Rail": "Направляющая",
    "Raised": "Приподнятый",
    "Ramp": "Рампа",
    "Room": "Комната",
    "Saw": "Пила",
    "Sawtooth": "Пилообразный",
    "Soft/R": "Мягкий/R",
    "Solid": "Сплошной",
    "Soundfonts": "Саундфонты",
    "Square": "Квадрат",
    "Stack": "Стопка",
    "Stairs": "Ступени",
    "Steppy": "Ступенчатый",
    "Sustaining": "Удерживаемый",
    "Tap": "Нажатие",
    "Tiny": "Крошечный",
    "Vectorscope": "Вектороскоп",
    "Warping...": "Деформация...",
    "Wave": "Волна",
    "X-Distortion": "X-Дисторшн",
    "apr": "апр",
    "audio": "аудио",
    "cathedral": "собор",
    "dec": "дек",
    "dual": "двойной",
    "grain": "зерно",
    "mar": "мар",
    "may": "май",
    "nov": "ноя",
    "random": "случайный",
    "reflection": "отражение",
    "self-conv": "самосвёртка",
    "sharp": "резкий",
    "smooth": "плавный",
    "stretch": "растяжение",
    "waveshaper": "волновой шейпер",
    "|Lookahead": "|Упреждение",
    "|Main": "|Основной",
    "|Mid": "|Середина",
    "|Oscilloscope": "|Осциллограф",
    "|Play": "|Воспроизведение",
    "|Pre-filter": "|Префильтр",
    "|Reverb...": "|Реверберация...",
    "|Saturation": "|Насыщение",
    "|Skew": "|Скос",
    "|Slice": "|Нарезка",
    "|Vectorscope": "|Вектороскоп",
    "|Velocity": "|Сила нажатия",
    "|^^T^Mute": "|^^T^Заглушение",
}
MANUAL.update(MANUAL_EXTRA)

# Only applied to rows that still contain stray Latin words.
TERM_FIXES = [
    ("Piano Roll", "Пиано-ролл"),
    ("Piano roll", "Пиано-ролл"),
    ("piano roll", "пиано-ролл"),
    ("Channel Rack", "Рэк каналов"),
    ("channel rack", "рэк каналов"),
    ("Step Sequencer", "Степ-секвенсор"),
    ("step sequencer", "степ-секвенсор"),
    ("Envelope Follower", "Следящая огибающая"),
    ("envelope follower", "следящая огибающая"),
    ("ZIP-архив", "ZIP-архив"),
]


def load_results() -> dict[str, str]:
    results: dict[str, str] = {}
    for f in sorted((BASE / "translations/batches/api").glob("*.json")):
        try:
            data = json.loads(f.read_text(encoding="utf-8"))
        except Exception:  # noqa: BLE001
            continue
        if isinstance(data, dict) and "items" in data:
            data = data["items"]
        for row in data:
            if isinstance(row, dict) and row.get("msgid") and row.get("ru"):
                results.setdefault(row["msgid"], row["ru"])
    return results


def main() -> int:
    validate.load_glossary(BASE / "glossary/terms_ru_en.json")
    entries = moe_codec.parse_mo((BASE / "research/de_plain.mo").read_bytes())[1:]
    catalog = {m.decode("utf-8", "replace"): s.decode("utf-8", "replace") for m, s in entries}
    results = load_results()

    fixes: dict[str, str] = {}
    stats = {"manual": 0, "amp": 0, "pipes": 0, "ws": 0, "terms": 0, "remaining": 0}
    remaining = []

    for msgid, ru in results.items():
        if msgid not in catalog:
            continue
        en, de = msgid, catalog[msgid]
        hard, _soft = validate.validate_item(en, de, ru)
        if not hard:
            continue
        candidate = None
        kind = ""

        if msgid in MANUAL:
            candidate = MANUAL[msgid]
            kind = "manual"
        elif any(h.startswith("amps") for h in hard):
            c = re.sub(r"\s*\(&[A-Za-zА-Яа-яЁё]\)$", "", ru)
            if c.count("&") == en.count("&"):
                candidate, kind = c, "amp"
        elif any(h.startswith("pipes") for h in hard):
            c = ru
            if en.startswith("|"):
                if c.startswith("||"):
                    c = c[1:]
                elif not c.startswith("|"):
                    c = "|" + c
            else:
                while c.startswith("|"):
                    c = c[1:]
            if c.count("|") == en.count("|"):
                candidate, kind = c, "pipes"
        elif any(h.startswith(("newlines", "trail_ws", "lead_ws")) for h in hard):
            c = ru.strip()
            lead = en[:len(en) - len(en.lstrip())]
            trail = en[len(en.rstrip()):]
            c = lead + c + trail
            candidate, kind = c, "ws"
        elif any(h.startswith("unexpected_latin") for h in hard):
            c = ru
            for a, b in TERM_FIXES:
                c = c.replace(a, b)
            if c != ru:
                candidate, kind = c, "terms"

        if candidate is not None:
            new_hard, _ = validate.validate_item(en, de, candidate)
            if not new_hard:
                fixes[msgid] = candidate
                stats[kind] += 1
                continue
        stats["remaining"] += 1
        remaining.append(msgid)

    out = BASE / "translations/batches/api_fixes.json"
    out.write_text(json.dumps({"entries": fixes}, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"fixes written: {len(fixes)} -> {out}")
    print("stats:", stats)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

# research/

Сюда складываются артефакты исследования (не попадают в git):

* `embedded_zh.mo` — plaintext-MO китайского пакета, вытащенный из
  `FLEngine_x64.dll` (`tools/moe_probe.py --dump-embedded`). Идеальный
  known-plaintext для разбора контейнера `.moe`.
* дампы памяти FL Studio с расшифрованным языковым пакетом.

Команды:

```powershell
python tools/moe_probe.py `
  --dll "C:\Program Files\Image-Line\FL Studio 2026\FLEngine_x64.dll" `
  --lang-dir "C:\Program Files\Image-Line\FL Studio 2026\System\Languages" `
  --dump-embedded research/embedded_zh.mo
```

Зачем: если получить из памяти работающего FL расшифрованный `.moe`,
мы получим пару «шифртекст ↔ открытый текст» для одного и того же файла.
Это либо вскроет контейнер (путь A), либо даст точный список строк для
рантайм-хука (путь B).

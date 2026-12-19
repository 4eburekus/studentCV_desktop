"""Докладывает папку поставки после PyInstaller и проверяет её целостность.

PyInstaller собирает код и библиотеки, но не модели: их 191 МБ, они лежат вне
репозитория в ~/.insightface, и в поставке им место отдельной папкой рядом с exe —
тогда модель можно заменить без пересборки.

Запуск после сборки:

    .venv\\Scripts\\python.exe -X utf8 prepare_bundle.py            # скопировать и проверить
    .venv\\Scripts\\python.exe -X utf8 prepare_bundle.py --check    # только проверить

Сам pyinstaller этот скрипт не вызывает и ничего не собирает.
"""

from __future__ import annotations

import argparse
import shutil
import sys
from pathlib import Path

PROJECT = Path(__file__).resolve().parent
DIST = PROJECT / "dist"

# Раскладка поставки — та же, что обещана в README и что ждёт config.resolve_paths.
BUNDLE = DIST / "studentCV-Я.В.К.А"
EXE = BUNDLE / "Я.В.К.А.exe"
INTERNAL = BUNDLE / "_internal"
MODELS = BUNDLE / "models" / "buffalo_l"

MODEL_FILES = ("det_10g.onnx", "w600k_r50.onnx")
SOURCE_MODELS = Path.home() / ".insightface" / "models" / "buffalo_l"

# Что обязано лежать ФАЙЛОМ. Это нативные DLL и те .py, которые мы сами кладём
# через datas: без qwindows.dll окно не создаётся вообще, без qpdf.dll отвалится
# выгрузка журнала, без cv_module не грузится модель. Каждый пункт — конкретная
# поломка, которую иначе ловишь уже на чужой машине.
#
# Имена сверены с фактическим venv: у cv2 модуль называется cv2.pyd (не cv2.dll),
# а PDF пишется плагином plugins/imageformats/qpdf.dll, а не отдельным Qt6Pdf.dll.
REQUIRED = [
    ("Qt-ядро", INTERNAL / "Qt6Core.dll"),
    ("Qt-виджеты", INTERNAL / "Qt6Widgets.dll"),
    ("Qt-gui (в нём QPdfWriter)", INTERNAL / "Qt6Gui.dll"),
    ("платформа Qt (без неё окно не создаётся)", INTERNAL / "plugins" / "platforms" / "qwindows.dll"),
    ("стиль Windows", INTERNAL / "plugins" / "styles" / "qmodernwindowsstyle.dll"),
    ("OpenCV", INTERNAL / "cv2" / "cv2.pyd"),
    ("FFmpeg для видеокодеков cv2", INTERNAL / "cv2" / "opencv_videoio_ffmpeg4140_64.dll"),
    ("ONNX Runtime", INTERNAL / "onnxruntime" / "capi" / "onnxruntime.dll"),
    ("PDF-плагин Qt (в нём вся запись PDF)", INTERNAL / "plugins" / "imageformats" / "qpdf.dll"),
    ("jpeg для QImage (эталоны лиц)", INTERNAL / "plugins" / "imageformats" / "qjpeg.dll"),
    ("cv_module: face.py", INTERNAL / "cv_module" / "insightface" / "face.py"),
    ("cv_module: matcher.py", INTERNAL / "cv_module" / "insightface" / "matcher.py"),
    ("cv_module: overlay.py", INTERNAL / "cv_module" / "insightface" / "overlay.py"),
]

# Чистые python-пакеты: PyInstaller прячет их код в архив PYZ внутри exe, поэтому
# папки может не быть — это не поломка. Проверяем как предупреждение и всё равно
# смотрим на размер: scipy и skimage на 147 МБ приползают только вместе с кодом.
PACKAGES = [
    ("numpy", INTERNAL / "numpy"),
    ("onnxruntime", INTERNAL / "onnxruntime"),
    ("insightface", INTERNAL / "insightface"),
    ("scipy (тянет insightface, исключить нельзя)", INTERNAL / "scipy"),
    ("skimage (тянет insightface, исключить нельзя)", INTERNAL / "skimage"),
    ("PIL", INTERNAL / "PIL"),
]


def human(size: int) -> str:
    return f"{size / 1024 / 1024:.1f} MiB"


def copy_models() -> list[str]:
    """Кладёт два нужных .onnx рядом с exe. Возвращает список сделанного."""

    if not SOURCE_MODELS.is_dir():
        raise SystemExit(
            f"нет каталога моделей: {SOURCE_MODELS}\n"
            "Запусти хотя бы один раз исходное приложение (main.py) — InsightFace "
            "скачает buffalo_l, после чего его можно положить в поставку."
        )

    missing = [name for name in MODEL_FILES if not (SOURCE_MODELS / name).is_file()]

    if missing:
        raise SystemExit(f"в {SOURCE_MODELS} нет файлов: {missing}")

    MODELS.mkdir(parents=True, exist_ok=True)
    done = []

    for name in MODEL_FILES:
        source = SOURCE_MODELS / name
        target = MODELS / name

        # Перетирать не будем: если в поставке уже лежит подменённая модель,
        # это чьё-то осознанное действие.
        if target.is_file() and target.stat().st_size == source.stat().st_size:
            done.append(f"{name}: уже на месте")
            continue

        shutil.copy2(source, target)
        done.append(f"{name}: скопирован ({human(source.stat().st_size)})")

    return done


def check() -> tuple[list[str], list[str]]:
    problems: list[str] = []
    notes: list[str] = []

    if not EXE.is_file():
        problems.append(f"нет exe: {EXE} — сначала собери через yavka.spec")
    else:
        notes.append(f"exe: {EXE.name} ({human(EXE.stat().st_size)})")

    for label, path in REQUIRED:
        if path.exists():
            notes.append(f"есть  {label}: {path.relative_to(BUNDLE)}")
        else:
            problems.append(f"нет  {label}: {path.relative_to(BUNDLE)}")

    for label, path in PACKAGES:
        if path.exists():
            size = sum(f.stat().st_size for f in path.rglob("*") if f.is_file())
            notes.append(f"есть  {label}: {path.relative_to(BUNDLE)} ({human(size)})")
        else:
            notes.append(
                f"нет папки {label} — возможно, уехал в архив PYZ; "
                "проверяется запуском (smoke-тест в плане сборки)"
            )

    for name in MODEL_FILES:
        target = MODELS / name

        if not target.is_file():
            problems.append(f"нет модели: {target.relative_to(BUNDLE)} (нужен prepare_bundle.py)")
        elif target.stat().st_size < 1_000_000:
            problems.append(f"модель подозрительно маленькая: {name} {human(target.stat().st_size)}")
        else:
            notes.append(f"модель: {name} ({human(target.stat().st_size)})")

    # Лишние тяжёлые вещи, которые обычно приползают сами собой.
    for name in ("Qt6WebEngineCore.dll", "Qt6Qml.dll", "Qt6Quick.dll", "D3Dcompiler_47.dll",
                 "opengl32sw.dll"):
        if (INTERNAL / name).exists():
            notes.append(f"лишнее: {name} тянется в поставку и раздувает её")

    total = sum(f.stat().st_size for f in BUNDLE.rglob("*") if f.is_file())
    notes.append(f"итого папка поставки: {human(total)} = {total / 1024 / 1024 / 1024:.2f} GiB")

    return problems, notes


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true", help="только проверить, ничего не копировать")
    args = parser.parse_args()

    if not BUNDLE.is_dir():
        print(f"папки поставки нет: {BUNDLE}")
        print("Сначала:  .venv\\Scripts\\pyinstaller.exe yavka.spec --noconfirm")
        return 1

    if not args.check:
        print(f"=== модели -> {MODELS} ===")

        for line in copy_models():
            print("   ", line)

    print("\n=== проверка поставки ===")
    problems, notes = check()

    for line in notes:
        print("   ", line)

    if problems:
        print("\nПРОБЛЕМЫ:")

        for line in problems:
            print("   !", line)

        return 1

    print("\nПоставка собрана целиком. Дальше: installer\\yavka.iss (Inno Setup).")
    return 0


if __name__ == "__main__":
    sys.exit(main())

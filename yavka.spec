# -*- mode: python ; coding: utf-8 -*-
"""Сборка поставки (PyInstaller, --onedir --windowed).

Запуск:  .venv\\Scripts\\pyinstaller.exe yavka.spec --noconfirm

Файл описывает ровно ту раскладку, что обещана в README:

    studentCV-Я.В.К.А/
    ├── Я.В.К.А.exe        этот spec
    ├── _internal/         Qt, cv2, onnxruntime, numpy, cv_module/
    ├── models/buffalo_l/  det_10g.onnx + w600k_r50.onnx (кладёт prepare_bundle.py)
    └── data/              создаётся при первом запуске

Модели и данные в exe НЕ заворачиваются намеренно: config.resolve_paths() ждёт их
рядом с exe, и папка models/ остаётся заменяемой без пересборки.
"""

import importlib.util
from pathlib import Path

from PyInstaller.utils.hooks import collect_all, collect_submodules

PROJECT = Path(SPECPATH)

# ---------------------------------------------------------------------------
# Пакеты, которые нужно утащить целиком: свои DLL, данные и подмодули.
#
# cv2 и onnxruntime — обязательны: оба несут нативные .dll, которые PyInstaller
# по одним только импортам не находит.
# ---------------------------------------------------------------------------
COLLECT_WHOLE = ["cv2", "onnxruntime", "numpy", "PIL", "openpyxl", "insightface", "skimage", "scipy"]

datas = []
binaries = []
hiddenimports = []

for package in COLLECT_WHOLE:
    package_datas, package_binaries, package_hidden = collect_all(package)
    datas += package_datas
    binaries += package_binaries
    hiddenimports += package_hidden

# ---------------------------------------------------------------------------
# Готовый CV-модуль кладётся ФАЙЛАМИ, а не импортируется: attendance_app
# добавляет его в sys.path в рантайме (config.add_cv_to_path), поэтому анализ
# PyInstaller этих импортов не видит.
#
# Куда именно — определяет config.RESOURCES_DIR: в onedir это .../_internal.
# Путь ниже обязан совпасть с Paths.cv_dir, иначеface.py не найдётся.
# ---------------------------------------------------------------------------
CV_TARGET = str(Path("cv_module") / "insightface")
datas.append((str(PROJECT / CV_TARGET), CV_TARGET))

# face.py импортирует insightface и PIL, matcher.py — numpy, overlay.py — cv2+PIL.
# Объявляем плоские модули явно по двум причинам: анализатор должен их увидеть,
# чтобы проследить эти зависимости (pathex ниже как раз добавляет их папку), и
# тогда они попадают в архив PYZ — то есть найдутся, даже если каталог с .py
# лег не туда.
hiddenimports += ["face", "matcher", "overlay"]

# xlrd импортируется внутри функции (import_export._read_xls) — анализатор его не
# видит. Добавляем только если пакет реально установлен: иначе сборка упадёт на
# отсутствующем модуле.
if importlib.util.find_spec("xlrd") is not None:
    hiddenimports += ["xlrd"]

# Qt: приложение живёт на QtWidgets/QtGui/QtCore. QPdfWriter — в QtGui
# (отдельного Qt6Pdf.dll в PySide6-Essentials нет, сборка это подтвердила),
# QImage/QPixmap — тоже QtGui.
hiddenimports += [
    "PySide6.QtCore",
    "PySide6.QtGui",
    "PySide6.QtWidgets",
    "sqlite3",
    "json",
    "unicodedata",
]

# Подмодули insightface, на которые он сам ссылается строками (face_analysis
# собирает имена модулей динамически — анализатор их не проследит).
hiddenimports += collect_submodules("insightface.model_zoo")
hiddenimports += collect_submodules("insightface.app")
hiddenimports += collect_submodules("insightface.alignment")
hiddenimports += collect_submodules("insightface.data")

hiddenimports = sorted(set(hiddenimports))

# ---------------------------------------------------------------------------
# Что выкидываем. scipy и scikit-image НЕ исключаем: insightface тянет skimage на
# верхнем уровне (face_align.py), без него FaceAnalysis не импортируется — это
# проверено блокировкой импорта.
# ---------------------------------------------------------------------------
EXCLUDES = [
    "tkinter",
    "matplotlib",
    "pandas",
    "pytest",
    "IPython",
    "jupyter",
    "notebook",
    "PySide6.QtWebEngineCore",
    "PySide6.QtWebEngineWidgets",
    "PySide6.QtQml",
    "PySide6.QtQuick",
    "PySide6.QtQuickWidgets",
    "PySide6.Qt3DCore",
    "PySide6.QtCharts",
    "PySide6.QtDataVisualization",
    "PySide6.QtMultimedia",
    "PySide6.QtNetwork",
    "PySide6.QtTest",
    "PySide6.QtXml",
    "PySide6.QtSvgWidgets",
]

a = Analysis(
    [str(PROJECT / "main.py")],
    pathex=[str(PROJECT), str(PROJECT / CV_TARGET)],
    binaries=binaries,
    datas=datas,
    hiddenimports=hiddenimports,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=EXCLUDES,
    noarchive=False,
)

pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="Я.В.К.А",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,          # UPX ломает подпись Qt-DLL и ловит ложные срабатывания AV
    console=False,      # --windowed: консольного окна behind не должно быть
    disable_windowed_traceback=True,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
    icon=None,
)

coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=False,
    upx_exclude=[],
    name="studentCV-Я.В.К.А",
)

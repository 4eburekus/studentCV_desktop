"""Пути, значения по умолчанию и подключение cv_module.

Все данные приложения лежат в папке data/ рядом с кодом: один файл SQLite
плюс папка эталонных фотографий. Это даёт требование «быстрое развертывание» —
перенос папки проекта на другую машину переносит и базу.
"""

from __future__ import annotations

import os
import sys
from dataclasses import dataclass
from pathlib import Path

APP_NAME = "Учёт посещаемости"

# Имя запускаемого файла — оно же имя папки поставки и папки данных в
# %LOCALAPPDATA%, если рядом с exe писать нельзя.
APP_EXE = "Я.В.К.А"

# В собранном виде (PyInstaller --onedir) модули лежат в _internal/ рядом с exe,
# поэтому __file__ указывает внутрь _internal, а не в корень поставки. Данные и
# модели при этом живут рядом с exe, значит корень берётся от самого запускаемого
# файла. В исходниках всё как раньше — родитель пакета.
FROZEN = bool(getattr(sys, "frozen", False))

# Папка репозитория: она остаётся правильной и в собранном виде, потому что
# считается от __file__, а не от exe. Нужна как fallback для ~/.insightface.
SOURCE_DIR = Path(__file__).resolve().parents[1]


@dataclass(frozen=True)
class Paths:
    """Корни приложения: где код, где данные, где модели."""

    base_dir: Path       # папка поставки: в ней exe, data/ и models/
    resources_dir: Path  # куда легли исходники: в onedir это .../_internal
    data_dir: Path
    models_dir: Path

    @property
    def cv_dir(self) -> Path:
        """Готовый CV-модуль: в onedir он замораживается внутрь _internal."""

        return self.resources_dir / "cv_module" / "insightface"


def resolve_paths(
    frozen: bool = FROZEN,
    executable: str | Path | None = None,
    meipass: str | Path | None = None,
    local_appdata: str | Path | None = None,
) -> Paths:
    """Собирает корни приложения для режима запуска — исходники или собранный exe.

    Функция, а не модульный код, намеренно: её можно проверить на любой раскладке,
    не подменяя sys.frozen и не перечитывая config. Перечитывание ломало бы всё
    вокруг — dataclass-ы из перечитанного модуля перестают быть равны объектам,
    созданным до перечитывания.
    """

    if not frozen:
        base = SOURCE_DIR
        data = base / "data"

        return Paths(base, base, data, base / "models")

    exe = Path(executable or sys.executable)
    base = exe.resolve().parent
    # _MEIPASS — каталог ресурсов, в onedir это .../_internal.
    resources = Path(meipass or getattr(sys, "_MEIPASS", base / "_internal")).resolve()

    sibling = base / "data"
    data = sibling if _is_writable(sibling) else _fallback_data_dir(local_appdata, base)

    return Paths(base, resources, data, base / "models")


def _fallback_data_dir(local_appdata: str | Path | None, base: Path) -> Path:
    """Куда класть данные, если рядом с exe писать нельзя.

    Без LOCALAPPDATA (бывает в сервисе или при странном окружении) отступать
    некуда: оставляем data/ там же, где она и так была бы.
    """

    value = local_appdata or os.environ.get("LOCALAPPDATA")

    if not value:
        return base / "data"

    return Path(value) / APP_EXE / "data"


def _is_writable(folder: Path) -> bool:
    """Можно ли реально писать в папку.

    os.access на Windows смотрит только признак «только для чтения» и не учитывает
    ACL, поэтому для Program Files он врёт: возвращает True, а запись падает с
    PermissionError. Единственная честная проверка — попытаться создать файл.
    """

    try:
        folder.mkdir(parents=True, exist_ok=True)
        probe = folder / ".write-probe"
        probe.write_bytes(b"")
        probe.unlink()

        return True
    except OSError:
        return False


PATHS = resolve_paths()

BASE_DIR = PATHS.base_dir
RESOURCES_DIR = PATHS.resources_dir
MODELS_DIR = PATHS.models_dir

DATA_DIR = PATHS.data_dir
DB_PATH = DATA_DIR / "attendance.db"
PHOTOS_DIR = DATA_DIR / "photos"
EXPORT_DIR = DATA_DIR / "exports"

# Готовый CV-модуль. Его файлы импортируют друг друга плоскими импортами
# (from face import ...), поэтому в sys.path добавляется сама папка.
CV_DIR = PATHS.cv_dir

# Имя модели совпадает с каталогом, который создаёт InsightFace при скачивании,
# поэтому одна и та же папка годится и для ~/.insightface, и для поставки.
MODEL_NAME = "buffalo_l"

# Нужны ровно эти два файла: детектор и recognition. Остальные три из buffalo_l
# (landmark_2d_106, landmark_3d_68, genderage) приложение не читает — см.
# cv_module/insightface/face.py, где allowed_modules ограничен двумя модулями.
MODEL_FILES = ("det_10g.onnx", "w600k_r50.onnx")


def bundled_model_dir() -> Path | None:
    """Папка models/buffalo_l рядом с exe, если в ней лежат нужные .onnx.

    Возвращает None, когда своей папки нет (запуск из исходников) — тогда
    InsightFace берёт ~/.insightface и скачивает модель сам, как раньше.
    """

    folder = MODELS_DIR / MODEL_NAME

    if all((folder / name).is_file() for name in MODEL_FILES):
        return folder

    return None

# Порог сходства из замеров cv_module/insightface/compare.py: камера против
# своего эталона даёт 0.64-0.74, против чужих фото не выше 0.17.
DEFAULT_THRESHOLD = 0.40

# Эмбеддинг лица стоит ~60 мс, поэтому он пересчитывается раз в интервал,
# а не на каждом кадре.
RECOGNITION_INTERVAL = 0.4
MAX_RECOGNIZED_FACES = 4

# Требование 8: от 1 до 5 эталонных фото на студента.
MAX_REFERENCES = 5

# Лицо мельче этой рамки не годится в эталоны — эмбеддинг по нему нестабилен.
MIN_FACE_PIXELS = 56

DEFAULT_CAMERA_INDEX = 0

# Размер, который просим у камеры. 720p — компромисс: лицо в кадре остаётся
# крупнее MIN_FACE_PIXELS, а embedding ещё успевает считаться в реальном времени.
CAMERA_WIDTH = 1280
CAMERA_HEIGHT = 720

# Перебор индексов при поиске камер. Windows нумерует устройства подряд, поэтому
# после двух пустых индексов смысла продолжать нет — а каждое промахнувшееся
# открытие стоит доли секунды.
CAMERA_SCAN_LIMIT = 10
CAMERA_SCAN_GAP = 2

# Как часто разрешён автоматический поиск камер (сек). Кнопка «Обновить» работает
# в обход задержки.
CAMERA_SCAN_COOLDOWN = 20.0

# Провайдеры onnxruntime по убыванию желательности. face.py читает PROVIDERS
# в момент вызова load_app(), поэтому приложение может выбрать режим, не
# редактируя cv_module.
GPU_PROVIDERS = ("CUDAExecutionProvider", "DmlExecutionProvider")
CPU_PROVIDER = "CPUExecutionProvider"

# Расписание пар по умолчанию — из README.md («Шаблонное расписание времени пар»).
DEFAULT_LESSONS: tuple[tuple[int, str, str], ...] = (
    (1, "08:30", "10:00"),
    (2, "10:10", "11:40"),
    (3, "11:50", "13:20"),
    (4, "14:00", "15:30"),
    (5, "15:40", "17:10"),
    (6, "17:20", "18:50"),
    (7, "19:00", "20:30"),
)

STATUS_PRESENT = "present"
STATUS_LATE = "late"
STATUS_ABSENT = "absent"

STATUS_LABELS = {
    STATUS_PRESENT: "+",
    STATUS_LATE: "О",
    STATUS_ABSENT: "-",
}

STATUS_NAMES = {
    STATUS_PRESENT: "Присутствовал",
    STATUS_LATE: "Опоздал",
    STATUS_ABSENT: "Отсутствовал",
}

# Даты столбцов журнала и порядок статусов при ручной правке.
STATUS_ORDER = (STATUS_PRESENT, STATUS_LATE, STATUS_ABSENT)

# Подсветка ячеек журнала и ленты распознаваний.
COLORS = {
    STATUS_PRESENT: "#dff6df",
    STATUS_LATE: "#fff3cd",
    STATUS_ABSENT: "#fadede",
}

IMAGE_EXTENSIONS = (".png", ".jpg", ".jpeg", ".bmp", ".webp")


@dataclass(frozen=True)
class Lesson:
    number: int
    start: str
    end: str

    @property
    def title(self) -> str:
        return f"{self.number} пара {self.start}-{self.end}"


def ensure_dirs() -> None:
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    PHOTOS_DIR.mkdir(parents=True, exist_ok=True)
    EXPORT_DIR.mkdir(parents=True, exist_ok=True)


def add_cv_to_path() -> None:
    """Делает модули cv_module/insightface импортируемыми по плоским именам."""

    path = str(CV_DIR)

    if path not in sys.path:
        sys.path.insert(0, path)

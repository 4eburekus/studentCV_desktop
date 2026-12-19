"""Пути в собранном виде (PyInstaller --onedir).

В onedir модули лежат в _internal/ рядом с exe, поэтому config не может выводить
корень поставки из __file__: он укажет внутрь _internal, а данные, модели и
cv_module должны находиться снаружи.

Проверяется resolve_paths() — чистая функция, которой раскладка передаётся
аргументами. Подменять sys.frozen и перечитывать config нельзя: перечитывание
пересоздаёт dataclass-ы модуля, и объекты, созданные до него, перестают быть
равны объектам после (на этом падали тесты расписания).
"""

from pathlib import Path

import pytest

from attendance_app import config
from attendance_app.config import Paths, resolve_paths

MISSING_DRIVE = "Z:\\nope"


@pytest.fixture
def bundle(tmp_path):
    """Папки, как их увидит приложение после сборки: exe, _internal, models."""

    root = tmp_path / "studentCV-Я.В.К.А"
    internal = root / "_internal"
    (internal / "cv_module" / "insightface").mkdir(parents=True)
    (internal / "cv_module" / "insightface" / "face.py").write_text("", encoding="utf-8")
    (root / "models" / "buffalo_l").mkdir(parents=True)

    return {"root": root, "internal": internal, "exe": root / f"{config.APP_EXE}.exe"}


# --------------------------------------------------------------------------- #
# Собранный exe
# --------------------------------------------------------------------------- #


def test_base_dir_is_exe_folder_not_internal(bundle):
    paths = resolve_paths(True, bundle["exe"], bundle["internal"])

    assert paths.base_dir == bundle["root"], "корень поставки должен быть папкой с exe"
    assert paths.base_dir != bundle["internal"], "BASE_DIR указал внутрь _internal"


def test_cv_dir_points_into_internal(bundle):
    """cv_module замораживается внутрь _internal, а не кладётся рядом с exe."""

    paths = resolve_paths(True, bundle["exe"], bundle["internal"])

    assert paths.resources_dir == bundle["internal"]
    assert paths.cv_dir == bundle["internal"] / "cv_module" / "insightface"
    assert paths.cv_dir.is_dir(), "cv_dir не совпал с тем, куда лёг модуль"


def test_data_dir_sits_next_to_exe(bundle, monkeypatch):
    monkeypatch.setenv("LOCALAPPDATA", str(bundle["root"].parent / "appdata"))
    paths = resolve_paths(True, bundle["exe"], bundle["internal"])

    assert paths.data_dir == bundle["root"] / "data"


def test_data_dir_moves_when_exe_folder_is_not_writable(tmp_path, monkeypatch):
    """В Program Files рядом с exe писать нельзя — данные уезжают в %LOCALAPPDATA%.

    Иначе приложение установится, запустится и упадёт на первой же отметке.
    """

    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "appdata"))
    # Несуществующий диск: рядом с exe нельзя ни создать папку, ни записать.
    paths = resolve_paths(True, f"{MISSING_DRIVE}\\{config.APP_EXE}.exe", f"{MISSING_DRIVE}\\_internal")

    assert paths.data_dir == tmp_path / "appdata" / config.APP_EXE / "data"


def test_missing_localappdata_falls_back_to_exe_folder(monkeypatch):
    """Если LOCALAPPDATA почему-то нет, падать нечем: остаёмся рядом с exe."""

    monkeypatch.delenv("LOCALAPPDATA", raising=False)
    paths = resolve_paths(True, f"{MISSING_DRIVE}\\{config.APP_EXE}.exe", f"{MISSING_DRIVE}\\_internal")

    assert paths.data_dir == paths.base_dir / "data"


def test_models_dir_is_next_to_exe(bundle):
    paths = resolve_paths(True, bundle["exe"], bundle["internal"])

    assert paths.models_dir == bundle["root"] / "models"


def test_internal_is_used_when_meipass_absent(bundle):
    """Без _MEIPASS считаем, что ресурсы в папке _internal — стандарт onedir."""

    paths = resolve_paths(True, bundle["exe"], None)

    assert paths.resources_dir == bundle["internal"]


# --------------------------------------------------------------------------- #
# Исходники
# --------------------------------------------------------------------------- #


def test_source_layout_is_unchanged():
    """Запуск из исходников работает как раньше — без main.py рядом тест упал бы."""

    paths = resolve_paths(False)

    assert paths.base_dir == config.SOURCE_DIR
    assert (paths.base_dir / "main.py").is_file()
    assert paths.resources_dir == paths.base_dir
    assert paths.data_dir == paths.base_dir / "data"
    assert paths.cv_dir == paths.base_dir / "cv_module" / "insightface"
    assert paths.models_dir == paths.base_dir / "models"


def test_module_constants_match_source_layout():
    """Константы модуля соответствуют нерасмороженному режиму — их читает всё приложение.

    DATA_DIR здесь не проверяется: autouse-фикстура isolated_paths переводит её в
    tmp_path для всех тестов, и это правильное поведение тестов.
    """

    assert config.FROZEN is False
    assert config.BASE_DIR == config.SOURCE_DIR
    assert config.RESOURCES_DIR == config.SOURCE_DIR
    assert config.CV_DIR == config.SOURCE_DIR / "cv_module" / "insightface"
    assert config.MODELS_DIR == config.SOURCE_DIR / "models"
    assert config.DB_PATH == config.DATA_DIR / "attendance.db"


def test_source_mode_creates_nothing(tmp_path, monkeypatch):
    """В исходниках режим не проверяет запись и не создаёт папок — просто пути."""

    home = tmp_path / "home"
    home.mkdir()
    monkeypatch.setattr(config, "SOURCE_DIR", home)

    paths = resolve_paths(False)

    assert list(home.iterdir()) == [], "режим нарезал папок"
    assert paths.data_dir == home / "data"


# --------------------------------------------------------------------------- #
# Папка моделей
# --------------------------------------------------------------------------- #


def test_bundled_model_dir_needs_both_onnx(tmp_path, monkeypatch):
    models = tmp_path / "models" / config.MODEL_NAME
    monkeypatch.setattr(config, "MODELS_DIR", tmp_path / "models")

    assert config.bundled_model_dir() is None, "папки нет, а модель уже найдена"

    models.mkdir(parents=True)

    for name in config.MODEL_FILES[:-1]:
        (models / name).write_bytes(b"")

    assert config.bundled_model_dir() is None, "модель найдена не со всеми файлами"

    for name in config.MODEL_FILES:
        (models / name).write_bytes(b"")

    assert config.bundled_model_dir() == models


def test_model_files_match_the_two_we_ship():
    """Имена файлов — часть контракта поставки; их проверяют и .spec, и инсталлятор."""

    assert config.MODEL_NAME == "buffalo_l"
    assert config.MODEL_FILES == ("det_10g.onnx", "w600k_r50.onnx")


def test_paths_is_immutable():
    """Paths — frozen dataclass: пути приложения не должны меняться на лету."""

    paths = resolve_paths(False)

    assert isinstance(paths, Paths)

    with pytest.raises(Exception):
        paths.base_dir = Path.cwd()


# --------------------------------------------------------------------------- #
# Подмена пути к моделям без правки cv_module
# --------------------------------------------------------------------------- #


class FakeFaceAnalysis:
    def __init__(self, name=None, **kwargs):
        self.name = name


def fake_cv_face():
    class Module:
        FaceAnalysis = FakeFaceAnalysis

    return Module()


def test_point_models_at_bundle_replaces_name(tmp_path, monkeypatch):
    from attendance_app.cv_service import RecognitionService

    folder = tmp_path / "buffalo_l"
    folder.mkdir()
    monkeypatch.setattr(config, "bundled_model_dir", lambda: folder)
    cv_face = fake_cv_face()

    source = RecognitionService._point_models_at_bundle(cv_face)

    assert source == str(folder)
    assert cv_face.FaceAnalysis(name="buffalo_l").name == str(folder)
    assert cv_face.FaceAnalysis(name="other").name == "other", "чужое имя менять нельзя"


def test_point_models_is_idempotent(tmp_path, monkeypatch):
    """load_model() зовут повторно при смене режима вычислений.

    Каждая повторная подмена оборачивала бы предыдущую — цепочка росла бы без
    предела, а ошибка внутри неё стала бы нечитаемой.
    """

    from attendance_app.cv_service import RecognitionService

    folder = tmp_path / "buffalo_l"
    folder.mkdir()
    monkeypatch.setattr(config, "bundled_model_dir", lambda: folder)
    cv_face = fake_cv_face()
    original = cv_face.FaceAnalysis

    RecognitionService._point_models_at_bundle(cv_face)
    RecognitionService._point_models_at_bundle(cv_face)

    assert cv_face._bundled_face_analysis is original
    assert cv_face.FaceAnalysis(name="buffalo_l").name == str(folder)


def test_point_models_keeps_default_when_no_bundle(monkeypatch):
    """Без своей папки всё остаётся как раньше: InsightFace сам берёт ~/.insightface."""

    from attendance_app.cv_service import RecognitionService

    monkeypatch.setattr(config, "bundled_model_dir", lambda: None)
    cv_face = fake_cv_face()
    original = cv_face.FaceAnalysis

    source = RecognitionService._point_models_at_bundle(cv_face)

    assert ".insightface" in source
    assert cv_face.FaceAnalysis is original
    assert cv_face.FaceAnalysis(name="buffalo_l").name == "buffalo_l"


# --------------------------------------------------------------------------- #
# cv_module остаётся нетронутым (README: «Готовый CV-модуль» менять нельзя)
# --------------------------------------------------------------------------- #


def test_cv_module_still_hardcodes_the_model_name():
    """Подмена держится на том, что face.py зовёт FaceAnalysis со своим именем.

    Если модуль перепишут на явный root=, этот тест попросит пересмотреть и
    _point_models_at_bundle, и способ передачи моделей в поставке.
    """

    face_py = (config.SOURCE_DIR / "cv_module" / "insightface" / "face.py").read_text(
        encoding="utf-8"
    )

    assert 'name="buffalo_l"' in face_py
    assert "from insightface.app import FaceAnalysis" in face_py

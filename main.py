"""Точка входа: python main.py или Я.В.К.А.exe из папки поставки."""

from __future__ import annotations

import sys
from pathlib import Path

# Позволяет запускать файл напрямую, без установки пакета в окружение. В собранном
# виде этот путь лишний (модули уже в архиве), но безвреден.
sys.path.insert(0, str(Path(__file__).resolve().parent))

LOG_NAME = "startup-error.log"


def fallback_log_dir() -> Path:
    """Куда писать, когда config не импортируется.

    Только что упал импорт attendance_app — самый частый провал первой сборки
    (недостающий hiddenimport, не положенный cv_module). Значит, пути из config
    недоступны, ищем папку сами: рядом с exe, как это делает config.resolve_paths.
    """

    if getattr(sys, "frozen", False):
        return Path(sys.executable).resolve().parent / "data"

    return Path(__file__).resolve().parent / "data"


def write_crash_log(error: BaseException, folder: Path | None = None) -> Path | None:
    """Пишет traceback рядом с данными приложения.

    В собранном виде консоль (--windowed) отсутствует, поэтому ошибка запуска —
    не найденный cv_module, отсутствующая модель, не пишущаяся папка — выглядела
    бы как «exe моргнул и закрылся». Файл остаётся единственным способом это увидеть.
    """

    import traceback

    try:
        target_dir = folder if folder is not None else _config_data_dir(error)
        target_dir.mkdir(parents=True, exist_ok=True)
        path = target_dir / LOG_NAME
        path.write_text("".join(traceback.format_exception(error)), encoding="utf-8")

        return path
    except Exception:  # noqa: BLE001 — писать некуда: тишина лучше повторного падения
        return None


def _config_data_dir(error: BaseException) -> Path:
    """Папка данных из config; если сам config не грузится — запасная."""

    try:
        from attendance_app.config import DATA_DIR
    except Exception:  # noqa: BLE001
        return fallback_log_dir()

    return DATA_DIR


def show_error(message: str) -> None:
    """Показывает причину запуска. Консоли в собранном виде нет.

    Qt может быть как раз тем, что не загрузилось, поэтому диалог через Qt —
    попытка, а не обязанность.
    """

    try:
        from PySide6.QtWidgets import QApplication, QMessageBox

        app = QApplication.instance() or QApplication([])
        QMessageBox.critical(None, "Я.В.К.А", message)

        return
    except Exception:  # noqa: BLE001
        pass

    try:
        import ctypes

        ctypes.windll.user32.MessageBoxW(None, message, "Я.В.К.А", 0x10)  # MB_ICONERROR
    except Exception:  # noqa: BLE001 — остаётся только stderr
        print(message, file=sys.stderr)


def run() -> int:
    # Импорты приложения внутри: падение импорта — такой же случай, как падение
    # окна, и оно должно попасть в лог, а не в молчаливый exit.
    from attendance_app.config import ensure_dirs
    from attendance_app.main_window import build_app

    ensure_dirs()

    app, window = build_app()
    window.show()

    return app.exec()


def main() -> int:
    try:
        return run()
    except Exception as error:  # noqa: BLE001 — показываем причину, а не молчим
        path = write_crash_log(error)
        message = f"Приложение не запустилось: {error}"

        if path is not None:
            message += f"\n\nПодробности: {path}"

        show_error(message)

        return 1


if __name__ == "__main__":
    raise SystemExit(main())

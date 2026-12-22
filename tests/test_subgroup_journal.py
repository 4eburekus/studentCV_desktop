"""Журнал на несколько групп сразу: подгруппы «4а» + «4б» -> общая «4».

Поток в универе делят на подгруппы, а дисциплину читают общую, поэтому журнал
ведут на обе сразу. Реализовано явно (состав групп выбирается при создании), а не
правилом про суффиксы: правило склеило бы самостоятельные группы вроде «ИС-21а» и
«ИС-21».

Проверяется и обратное: существующий журнал одной подгруппы не должен потерять
свои отметки.
"""

from datetime import date

import pytest

from attendance_app import names
from attendance_app.db import Database


@pytest.fixture
def subgroups(db):
    """Две подгруппы по несколько человек и одна самостоятельная группа."""

    ids = {}

    for name in ("Аистов А. А.", "Бобр Б. Б."):
        ids[name] = db.add_student(name, "23-ИСбо-4а")

    for name in ("Волк В. В.", "Гусь Г. Г.", "Дельфин Д. Д."):
        ids[name] = db.add_student(name, "23-ИСбо-4б")

    ids["Еж Е. Е."] = db.add_student("Еж Е. Е.", "ИС-21")
    ids["Ёжик Ё. Ё."] = db.add_student("Ёжик Ё. Ё.", "ИС-21а")

    return ids


# --------------------------------------------------------------------------- #
# Разбор имени группы
# --------------------------------------------------------------------------- #


def test_split_subgroup_finds_suffix():
    assert names.split_subgroup("23-ИСбо-4б") == ("23-ИСбо-4", "б")
    assert names.split_subgroup("23-ИСбо-4а") == ("23-ИСбо-4", "а")
    assert names.split_subgroup("23-ИСбо-4") == ("23-ИСбо-4", "")
    assert names.split_subgroup("ИС-21") == ("ИС-21", "")


def test_split_subgroup_ignores_latin_and_other_letters():
    """Суффикс — только «а»/«б»: «4в» остаётся самостоятельной группой."""

    assert names.split_subgroup("23-ИСбо-4в") == ("23-ИСбо-4в", "")
    assert names.split_subgroup("group-a") == ("group-a", "")


def test_subgroup_partner():
    assert names.subgroup_partner("23-ИСбо-4а") == "23-ИСбо-4б"
    assert names.subgroup_partner("23-ИСбо-4б") == "23-ИСбо-4а"
    assert names.subgroup_partner("23-ИСбо-4") == ""


def test_group_label_collapses_subgroups():
    assert names.group_label(["23-ИСбо-4а", "23-ИСбо-4б"]) == "23-ИСбо-4"
    assert names.group_label(["23-ИСбо-4а"]) == "23-ИСбо-4а"


def test_group_label_joins_unrelated_groups():
    assert names.group_label(["ИС-21", "ИС-22"]) == "ИС-21 + ИС-22"


def test_group_label_keeps_base_when_group_and_subgroup_together():
    """База и её подгруппа вместе — это не «общая группа», а две разные."""

    assert names.group_label(["23-ИСбо-4", "23-ИСбо-4б"]) == "23-ИСбо-4 + 23-ИСбо-4б"


# --------------------------------------------------------------------------- #
# Хранилище
# --------------------------------------------------------------------------- #


def test_journal_can_span_two_subgroups(db, subgroups):
    journal_id = db.add_journal(
        "Матан", "23-ИСбо-4", groups=["23-ИСбо-4а", "23-ИСбо-4б"]
    )

    students = db.students_of_journal(journal_id)

    assert [r["full_name"] for r in students] == [
        "Аистов А. А.",
        "Бобр Б. Б.",
        "Волк В. В.",
        "Гусь Г. Г.",
        "Дельфин Д. Д.",
    ]
    assert db.get_journal(journal_id)["student_count"] == 5


def test_merged_journal_excludes_other_groups(db, subgroups):
    journal_id = db.add_journal("Матан", "23-ИСбо-4", groups=["23-ИСбо-4а", "23-ИСбо-4б"])

    names_in = {r["full_name"] for r in db.students_of_journal(journal_id)}

    assert "Еж Е. Е." not in names_in
    assert "Ёжик Ё. Ё." not in names_in


def test_label_is_not_registered_as_a_group(db, subgroups):
    """Подпись «23-ИСбо-4» сама по себе группой не становится.

    Иначе в фильтре групп появилась бы фантомная группа, в которой нет студентов.
    """

    db.add_journal("Матан", "23-ИСбо-4", groups=["23-ИСбо-4а", "23-ИСбо-4б"])

    assert "23-ИСбо-4" not in db.journal_groups()


def test_single_group_journal_needs_no_groups_argument(db, subgroups):
    """Старый способ вызова работает как раньше — иначе сломались бы все тесты."""

    journal_id = db.add_journal("Матан", "23-ИСбо-4а")

    assert db.journal_group_list(journal_id) == ["23-ИСбо-4а"]
    assert len(db.students_of_journal(journal_id)) == 2


def test_journal_of_base_group_includes_students_written_to_base(db, subgroups):
    """Если студент записан в общую группу напрямую, он тоже попадает в журнал."""

    db.add_student("Крот К. К.", "23-ИСбо-4")
    journal_id = db.add_journal(
        "Матан", "23-ИСбо-4", groups=["23-ИСбо-4", "23-ИСбо-4а", "23-ИСбо-4б"]
    )

    assert len(db.students_of_journal(journal_id)) == 6


def test_duplicate_students_are_not_counted_twice(db, subgroups):
    """Группа и её подгруппа отмечены вместе — строки не дублируются.

    Состав выбирается руками, поэтому такая комбинация возможна.
    """

    journal_id = db.add_journal("Матан", "23-ИСбо-4", groups=["23-ИСбо-4а", "23-ИСбо-4а"])

    assert len(db.students_of_journal(journal_id)) == 2
    assert db.journal_group_list(journal_id) == ["23-ИСбо-4а"]


def test_group_filter_finds_merged_journal_by_any_part(db, subgroups):
    """Фииск списка журналов по группе ищет по составу, а не по подписи."""

    journal_id = db.add_journal("Матан", "23-ИСбо-4", groups=["23-ИСбо-4а", "23-ИСбо-4б"])
    titles = {r["id"] for probe in ("23-ИСбо-4а", "23-ИСбо-4б") for r in db.journals(probe)}

    assert journal_id in titles


def test_journal_groups_roundtrip(db, subgroups):
    journal_id = db.add_journal("Матан", "23-ИСбо-4", groups=["23-ИСбо-4а", "23-ИСбо-4б"])

    assert db.journal_group_list(journal_id) == ["23-ИСбо-4а", "23-ИСбо-4б"]


def test_rename_group_replaces_only_the_label(db, subgroups):
    """Смена написания («ис-21» -> «ИС-21») не должна терять остальные группы."""

    journal_id = db.add_journal("Матан", "ис-21", groups=["ис-21", "23-ИСбо-4б"])
    assert db.rename_journal(journal_id, "Матан", "ИС-21") is True

    assert db.journal_group_list(journal_id) == ["23-ИСбо-4б", "ИС-21"]
    # Еж (ИС-21) + трое из 4б.
    assert len(db.students_of_journal(journal_id)) == 4


def test_journal_rows_come_from_all_groups(db, subgroups):
    """db.journal() — источник строк таблицы, и он обязан знать про состав групп.

    Этот метод выбирает студентов отдельно от students_of_journal(), и если он
    сверяется с подписью журнала, таблица выходит пустой: у журнала «23-ИСбо-4»
    студентов с такой группой в базе нет.
    """

    journal_id = db.add_journal("Матан", "23-ИСбо-4", groups=["23-ИСбо-4а", "23-ИСбо-4б"])
    students, dates, cells = db.journal(journal_id)

    assert len(students) == 5
    assert {s["group_number"] for s in students} == {"23-ИСбо-4а", "23-ИСбо-4б"}
    assert students == db.students_of_journal(journal_id)


def test_journal_rows_match_the_counter(db, subgroups):
    """Счётчик в списке журналов и строки таблицы считаются одинаково."""

    journal_id = db.add_journal("Матан", "23-ИСбо-4", groups=["23-ИСбо-4а", "23-ИСбо-4б"])
    students, _dates, _cells = db.journal(journal_id)

    assert db.get_journal(journal_id)["student_count"] == len(students)


def test_export_includes_both_groups(db, subgroups, tmp_path):
    """Выгрузка берёт строки из db.journal() — тот же путь, что и таблица.

    Здесь баг проявлялся как пустой отчёт: заголовок «23-ИСбо-4» есть, строк нет.
    """

    from attendance_app import import_export

    journal_id = db.add_journal("Матан", "23-ИСбо-4", groups=["23-ИСбо-4а", "23-ИСбо-4б"])
    day = date(2026, 12, 22)
    db.add_day(journal_id, day)
    db.mark(journal_id, subgroups["Аистов А. А."], day, "present", manual=True)
    db.mark(journal_id, subgroups["Волк В. В."], day, "present", manual=True)

    target = tmp_path / "journal.csv"
    import_export.export_journal(db, target, journal_id)

    text = target.read_text(encoding="utf-8-sig")
    lines = [line for line in text.splitlines() if line.strip()]

    assert len(lines) == 6, f"строк с учётом заголовка: {len(lines)}\n{text}"
    assert "Аистов А. А." in text and "Волк В. В." in text, text
    assert "23-ИСбо-4а" in text and "23-ИСбо-4б" in text


def test_marks_survive_for_other_group_members(db, subgroups):
    """Отметка студента подгруппы в общем журнале ставится как обычно."""

    journal_id = db.add_journal("Матан", "23-ИСбо-4", groups=["23-ИСбо-4а", "23-ИСбо-4б"])
    day = date(2026, 12, 22)
    db.add_day(journal_id, day)

    db.mark(journal_id, subgroups["Волк В. В."], day, "present", manual=True)

    assert db.get_mark(journal_id, subgroups["Волк В. В."], day) is not None


def test_existing_single_group_journal_keeps_its_marks(db, subgroups):
    """Журнал подгруппы, заведённый до объединения, не должен потерять отметки."""

    journal_id = db.add_journal("Управление", "23-ИСбо-4б")
    day = date(2026, 12, 20)
    db.add_day(journal_id, day)
    db.mark(journal_id, subgroups["Гусь Г. Г."], day, "present", manual=True)

    # Второй журнал — на обе подгруппы.
    merged = db.add_journal("Управление", "23-ИСбо-4", groups=["23-ИСбо-4а", "23-ИСбо-4б"])

    assert db.journal_group_list(journal_id) == ["23-ИСбо-4б"]
    assert db.get_journal(journal_id)["mark_count"] == 1
    assert db.get_journal(merged)["mark_count"] == 0


def test_links_survive_reopening_the_database(db, subgroups):
    """Состав хранится в таблице, а не в памяти: повторное открытие его видит."""

    path = db.path
    journal_id = db.add_journal("Матан", "23-ИСбо-4", groups=["23-ИСбо-4а", "23-ИСбо-4б"])
    db.close()

    again = Database(path)

    try:
        assert again.journal_group_list(journal_id) == ["23-ИСбо-4а", "23-ИСбо-4б"]
        assert len(again.students_of_journal(journal_id)) == 5
    finally:
        again.close()


def test_journal_delete_removes_links(db, subgroups):
    journal_id = db.add_journal("Матан", "23-ИСбо-4", groups=["23-ИСбо-4а", "23-ИСбо-4б"])
    db.delete_journal(journal_id)

    assert db.journal_group_list(journal_id) == []
    assert db.journal_groups() == []


def test_backfill_gives_existing_journals_their_group(tmp_path):
    """Журналы, созданные до появления состава групп, не должны стать пустыми."""

    import sqlite3

    path = tmp_path / "old.db"
    con = sqlite3.connect(path)

    con.executescript(
        """
        CREATE TABLE journals (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            subject TEXT NOT NULL,
            group_number TEXT NOT NULL,
            created_at TEXT NOT NULL,
            UNIQUE (subject, group_number)
        );
        CREATE TABLE students (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            group_number TEXT NOT NULL,
            full_name TEXT NOT NULL,
            created_at TEXT NOT NULL
        );
        """
    )
    con.execute(
        "INSERT INTO journals (subject, group_number, created_at) VALUES ('Старый', 'ИС-21', 'now')"
    )
    con.execute(
        "INSERT INTO students (group_number, full_name, created_at) VALUES ('ИС-21', 'Студент', 'now')"
    )
    con.commit()
    con.close()

    fresh = Database(path)

    try:
        journal_id = fresh.journals()[0]["id"]
        assert fresh.journal_group_list(journal_id) == ["ИС-21"]
        assert len(fresh.students_of_journal(journal_id)) == 1
        assert fresh.get_journal(journal_id)["student_count"] == 1
    finally:
        fresh.close()


# --------------------------------------------------------------------------- #
# Поток камеры: сверка группы
# --------------------------------------------------------------------------- #


def test_recognition_marks_student_of_any_journal_group(db, subgroups):
    """Студент подгруппы «а» отмечается в журнале «4» — сверка идёт по составу."""

    from attendance_app.cv_service import RecognitionService

    journal_id = db.add_journal("Матан", "23-ИСбо-4", groups=["23-ИСбо-4а", "23-ИСбо-4б"])
    service = RecognitionService(db)
    service.set_journal(journal_id)

    assert service.journal_groups == ["23-ИСбо-4а", "23-ИСбо-4б"]

    # mark_present берёт сегодняшнюю дату и группу студента из базы.
    today = date.today()
    db.add_day(journal_id, today)

    assert service.mark_present(subgroups["Аистов А. А."]) is True
    assert service.mark_present(subgroups["Еж Е. Е."]) is False

    assert db.get_mark(journal_id, subgroups["Аистов А. А."], today) is not None
    assert db.get_mark(journal_id, subgroups["Еж Е. Е."], today) is None


def test_journal_group_property_still_returns_label(db, subgroups):
    """Старое свойство не убрано: на него опирается подпись ленты на вкладке."""

    from attendance_app.cv_service import RecognitionService

    journal_id = db.add_journal("Матан", "23-ИСбо-4", groups=["23-ИСбо-4а", "23-ИСбо-4б"])
    service = RecognitionService(db)
    service.set_journal(journal_id)

    assert service.journal_group == "23-ИСбо-4"


def test_other_group_message_lists_all_groups(db, subgroups):
    """Сообщение об отказе перечисляет группы журнала, а не одну подпись."""

    from attendance_app.cv_service import RecognitionService

    journal_id = db.add_journal("Матан", "23-ИСбо-4", groups=["23-ИСбо-4а", "23-ИСбо-4б"])
    service = RecognitionService(db)
    service.set_journal(journal_id)

    statuses = []
    service.on_status = statuses.append

    db.add_day(journal_id, date.today())
    service.mark_present(subgroups["Еж Е. Е."])

    text = " ".join(statuses)
    assert "23-ИСбо-4а" in text and "23-ИСбо-4б" in text


# --------------------------------------------------------------------------- #
# Диалог мультивыбора
# --------------------------------------------------------------------------- #


def make_dialog(db, **kwargs):
    from attendance_app.ui.journal_tab import JournalDialog

    return JournalDialog(
        None, groups=db.groups(), students_in_group=lambda g: db.students(group_number=g), **kwargs
    )


def check_groups(dialog, wanted: list[str]) -> None:
    from PySide6.QtCore import Qt

    for index in range(dialog.group_list.count()):
        item = dialog.group_list.item(index)
        item.setCheckState(
            Qt.CheckState.Checked if item.data(Qt.ItemDataRole.UserRole) in wanted
            else Qt.CheckState.Unchecked
        )


def test_dialog_lists_groups_with_counts(db, subgroups, qapp):
    dialog = make_dialog(db)
    texts = [dialog.group_list.item(i).text() for i in range(dialog.group_list.count())]

    assert any("23-ИСбо-4а — 2 студ." == t for t in texts), texts
    assert any("23-ИСбо-4б — 3 студ." == t for t in texts), texts


def test_dialog_returns_label_and_groups(db, subgroups, qapp):
    dialog = make_dialog(db)
    dialog.subject.setText("Матан")
    check_groups(dialog, ["23-ИСбо-4а", "23-ИСбо-4б"])

    subject, label, chosen = dialog.values()

    assert subject == "Матан"
    assert label == "23-ИСбо-4"
    assert chosen == ["23-ИСбо-4а", "23-ИСбо-4б"]
    assert "13" not in dialog.hint.text()  # в фикстуре 5 студентов, не 13
    assert "студентов суммарно: 5" in dialog.hint.text()


def test_dialog_single_group_label_is_the_group(db, subgroups, qapp):
    dialog = make_dialog(db)
    check_groups(dialog, ["23-ИСбо-4а"])

    assert dialog.values()[1] == "23-ИСбо-4а"


def test_dialog_unrelated_groups_join_with_plus(db, subgroups, qapp):
    dialog = make_dialog(db)
    check_groups(dialog, ["ИС-21", "ИС-21а"])

    assert dialog.values()[1] == "ИС-21 + ИС-21а"


def test_dialog_hint_updates_after_manual_group(db, subgroups, qapp):
    """Подсказка обязана пересчитаться: itemChanged на добавление не приходит."""

    dialog = make_dialog(db)
    dialog.extra.setText("Новая-группа")
    dialog._add_extra_group()

    assert "Новая-группа" in dialog.selected_groups()
    assert "Групп: 1" in dialog.hint.text()


def test_dialog_locked_keeps_composition_readonly(db, subgroups, qapp):
    journal_id = db.add_journal("Матан", "23-ИСбо-4", groups=["23-ИСбо-4а", "23-ИСбо-4б"])
    row = db.get_journal(journal_id)

    dialog = make_dialog(
        db,
        subject=row["subject"],
        selected=db.journal_group_list(journal_id),
        label=row["group_number"],
        locked=True,
    )

    assert not dialog.group_list.isEnabled()
    assert not dialog.extra.isEnabled()
    # Отметки трогать нельзя, поэтому состав возвращается исходный, даже если
    # состояние чекбоксов сменили программно.
    check_groups(dialog, ["23-ИСбо-4а"])
    subject, label, chosen = dialog.values()

    assert label == "23-ИСбо-4", "в locked-режиме подпись потерялась"
    assert chosen == ["23-ИСбо-4а", "23-ИСбо-4б"]


def test_table_shows_students_of_both_groups(window, qapp, db, subgroups):
    """Тот самый симптом: журнал двух подгрупп показывал пустую таблицу.

    Вкладка наполняет таблицу через db.journal(), а он выбирает студентов отдельно
    от students_of_journal(). Проверка идёт по реальному виджету, потому что
    тесты слоя данных эту развилку не покрывают.
    """

    tab = window.journal
    journal_id = db.add_journal("Матан", "23-ИСбо-4", groups=["23-ИСбо-4а", "23-ИСбо-4б"])

    tab.reload()
    position = tab.journal_box.findData(journal_id)
    assert position >= 0, "объединённый журнал не появился в списке"

    tab.journal_box.setCurrentIndex(position)
    tab._on_journal_switch()
    qapp.processEvents()

    assert tab.table.rowCount() == 5, f"строк в таблице: {tab.table.rowCount()}"
    shown = {tab.names.item(row, 1).text() for row in range(tab.names.rowCount())}
    assert shown == {"Аистов А. А.", "Бобр Б. Б.", "Волк В. В.", "Гусь Г. Г.", "Дельфин Д. Д."}
    groups = {tab.names.item(row, 0).text() for row in range(tab.names.rowCount())}
    assert groups == {"23-ИСбо-4а", "23-ИСбо-4б"}


def test_camera_tab_lists_journal_groups(window, qapp, db, subgroups):
    """На вкладке «Камера» видно, чьи студенты отмечаются, а не только подпись."""

    journal_id = db.add_journal("Матан", "23-ИСбо-4", groups=["23-ИСбо-4а", "23-ИСбо-4б"])
    window.service.set_journal(journal_id)
    window.camera.show_journal()
    qapp.processEvents()

    assert "23-ИСбо-4" in window.camera.journal_label.text()
    tip = window.camera.journal_label.toolTip()
    assert "23-ИСбо-4а" in tip and "23-ИСбо-4б" in tip


def test_creating_journal_through_dialog_path(db, subgroups, qapp):
    """Весь путь: диалог -> add_journal -> журнал показывает студентов обеих групп."""

    dialog = make_dialog(db)
    dialog.subject.setText("Матан")
    check_groups(dialog, ["23-ИСбо-4а", "23-ИСбо-4б"])
    subject, label, chosen = dialog.values()

    journal_id = db.add_journal(subject, label, groups=chosen)
    students = db.students_of_journal(journal_id)

    assert len(students) == 5
    assert {s["group_number"] for s in students} == {"23-ИСбо-4а", "23-ИСбо-4б"}
    assert db.journal_title(db.get_journal(journal_id)) == "Матан — 23-ИСбо-4"

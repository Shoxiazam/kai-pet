"""Кай: правила настроения, жесты, облачко, команды."""
import os
import sys
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from unittest.mock import MagicMock  # noqa: E402

import pytest  # noqa: E402
from PySide6.QtCore import QPoint  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

from kai_pet import config, pet as pet_module  # noqa: E402
from kai_pet.pet import app_mood, background_mood, look_at, meaning_mood  # noqa: E402


# --- правила без Qt ---
def test_app_mood_first_match_wins():
    moods = config.Config().moods
    assert app_mood(moods, "Котики — YouTube — Google Chrome", "chrome.exe") == "playful"
    assert app_mood(moods, "Новая вкладка", "chrome.exe") == "calm"
    assert app_mood(moods, "main.py", "Code.exe") == "focused"
    assert app_mood(moods, "", "explorer.exe") is None


def test_background_mood_rules():
    assert background_mood("focused", 15, 60, 3600) == "focused"
    assert background_mood(None, 15, 60, 3600) == "idle"
    assert background_mood(None, 8, 60, 3600) == "curious"
    assert background_mood(None, 2, 60, 3600) == "sleepy"
    assert background_mood("focused", 2, 60, 3600) == "caring"
    long_work = 3600 + pet_module.TIRED_EVERY_S * 2 + 5
    assert background_mood("focused", 15, long_work, 3600) == "tired"
    assert background_mood("focused", 15, long_work + 60, 3600) == "focused"


def test_look_at_directions():
    assert look_at(0, 0, 240, 75) == "curious"
    assert look_at(-150, 10, 240, 75) == "look_a08"         # влево
    assert look_at(150, -10, 240, 75) == "look_a00"         # вправо
    assert look_at(10, -150, 240, 75) == "look_a12"         # вверх
    assert look_at(10, 150, 240, 75) == "look_a04"          # вниз
    assert look_at(120, 120, 240, 75) == "look_a02"         # по диагонали — не только 4 стороны
    assert look_at(-80, -40, 240, 75) == "look_n09"         # курсор рядом — смотрит чуть-чуть
    assert look_at(500, 0, 240, 75) is None


def test_meaning_mood():
    assert meaning_mood("я так устал", "Понимаю") == "caring"
    assert meaning_mood("спасибо!", "Пожалуйста") == "excited"
    assert meaning_mood("удали папку", "Осторожно: это удалит 40 файлов") == "cautious"
    assert meaning_mood("открой что-нибудь", "Что открыть?") == "curious"
    assert meaning_mood("открой почту", "Готово, открыл") == "proud"
    assert meaning_mood("сколько времени", "15:20") is None


def test_every_mood_and_gesture_has_frames():
    a = pet_module.ASSETS
    for mood in set(config.Config().moods.values()):
        assert (a / "moods" / mood).is_dir(), mood
    for g in pet_module.GESTURES:
        assert (a / "frames" / g).is_dir(), g


def test_config_file(tmp_path):
    f = tmp_path / "kai.json"
    f.write_text('{"size": 180, "hints": false, "moods": {"figma": "inspired"}, "nonsense": 1}', encoding="utf-8")
    c = config.load(f)
    assert c.size == 180 and c.hints is False and c.moods == {"figma": "inspired"}
    f.write_text("{broken", encoding="utf-8")
    assert config.load(f) == config.Config()          # битый файл не роняет Кая
    assert config.load(tmp_path / "missing.json") == config.Config()


# --- окно Кая ---
@pytest.fixture
def pet(monkeypatch, tmp_path):
    QApplication.instance() or QApplication([])
    monkeypatch.setenv("KAI_PET_STATE", str(tmp_path / "state.json"))   # образ — свой у каждого теста
    monkeypatch.setattr(pet_module, "active_window", lambda: ("", "explorer.exe"))
    monkeypatch.setattr(pet_module, "input_idle_s", lambda: 0.0)
    monkeypatch.setattr(pet_module, "audio_peak", lambda: 0.0)
    monkeypatch.setattr(pet_module, "battery", lambda: None)
    monkeypatch.setattr(pet_module, "cpu_load", lambda: None)
    monkeypatch.setenv("KAI_PET_USAGE", str(tmp_path / "usage.json"))
    pet_module.save_state("morning_day", __import__("datetime").date.today().isoformat())   # уже здоровался
    pet_module.save_state("report_day", __import__("datetime").date.today().isoformat())   # вечерний отчёт уже был
    monkeypatch.setattr(pet_module, "audible_apps", lambda: None)
    monkeypatch.setattr(pet_module, "window_at", lambda x, y, skip: None)
    monkeypatch.setattr(pet_module, "background_mood", lambda app, *_: app or "idle")
    p = pet_module.Pet()
    p.once = None
    monkeypatch.setattr(p, "_cursor", lambda: QPoint(-5000, -5000))   # курсор далеко
    yield p
    p.shutdown()                       # окна — до закрытия Qt, иначе падение на выходе


def test_status_flow(pet):
    pet.set_status("working")
    assert pet.current() == "working"
    pet.ask("Удалить?")
    assert pet.current() == "waiting" and pet.bubble.asking
    pet.bubble.yes.click()
    pet.set_status("idle")
    pet.hear("открой почту")
    pet.done("Готово, открыл почту")
    assert pet.current() == "checking"
    pet.once = None
    assert pet.current() == "proud"


def _play_for(pet, seconds: float) -> None:
    """Кадры идут по часам: «прошло seconds секунд» — сдвигаем начало анимации и тикаем."""
    pet._tick()
    pet._anim_t0 -= seconds
    pet._tick()


def test_fail_then_back_to_background(pet):
    pet.failed()
    pet.done("Не вышло")
    assert pet.current() == "fail"
    frames, fps = pet._frames("fail")
    _play_for(pet, len(frames) / fps + 0.01)
    assert pet.current() == "idle"


def test_gesture_repeats(pet):
    pet.gesture("heart", 2)
    frames, fps = pet._frames("heart")
    once = len(frames) / fps
    _play_for(pet, once + 0.01)
    assert pet.current() == "heart"                       # второй раз
    _play_for(pet, once + 0.01)
    assert pet.current() == "idle"


def test_emotion_gesture_is_timed(pet):
    pet.gesture("surprised", 2)
    assert pet.current() == "surprised"
    pet.flash = ("surprised", 0)
    assert pet.current() == "idle"


def test_command_shows_gesture_and_says(pet):
    assert pet.command("Передай Антону привет")
    assert pet.current() == "wave" and pet.bubble.text.text() == "Антон, привет!"
    assert pet.command("покажи сердечко") and pet.current() == "heart"
    assert not pet.command("напиши Антону в телеграм")


def test_program_in_front_sets_mood(pet, monkeypatch):
    monkeypatch.setattr(pet_module, "active_window", lambda: ("main.py", "Code.exe"))
    pet._observe()
    assert pet.current() == "focused"

    def closed():
        raise OSError("окно закрылось")
    monkeypatch.setattr(pet_module, "active_window", closed)
    pet._observe()
    assert pet.current() == "idle"


def test_cursor_and_sleep(pet, monkeypatch):
    c = pet.geometry().center()
    monkeypatch.setattr(pet, "_cursor", lambda: QPoint(c.x() - 250, c.y()))
    assert pet.current() == "look_a08"
    pet.music = True
    assert pet.current() in pet_module.DANCES                    # под музыку танцует, а не смотрит на курсор
    pet.music = False
    pet._tick()
    assert pet._pix is not None and pet.shown == "look_a08"     # кадр взгляда нашёлся
    monkeypatch.setattr(pet, "_cursor", lambda: QPoint(-5000, -5000))
    pet.last_event -= 3600
    monkeypatch.setattr(pet_module, "input_idle_s", lambda: 3600.0)
    assert pet.current() == "bed"                                # спит в кроватке


def test_hints_break_and_welcome(pet, monkeypatch):
    pet.show()
    pet.session_start -= pet.cfg.tired_after_min * 60 + 10
    pet.last_hint -= pet.cfg.break_hint_every_min * 60 + 10
    pet._observe()
    assert pet.bubble.isVisible() and pet.bubble.text.text() in pet_module.BREAK_HINTS
    pet.bubble.hide()
    monkeypatch.setattr(pet_module, "input_idle_s", lambda: pet.cfg.welcome_after_min * 60 + 5)
    pet._observe()
    monkeypatch.setattr(pet_module, "input_idle_s", lambda: 0.2)
    pet._observe()
    assert pet.current() == "wave" and pet.bubble.text.text() in pet_module.WELCOME_HINTS


def test_click_waves(pet):
    from PySide6.QtCore import Qt
    from PySide6.QtTest import QTest
    QTest.mouseClick(pet, Qt.LeftButton)
    assert pet.current() == "wave"


def test_cache_bounded(pet):
    for name in ["idle", "wave", "working", "waiting", "checking", "fail", "curious", "calm", "focused",
                 "playful", "sleepy", "tired", "caring", "look_left", "heart", "dance"]:
        pet._frames(name)
    assert len(pet.cache) <= pet_module.CACHE_MAX


def test_missing_assets_raise(tmp_path):
    QApplication.instance() or QApplication([])
    with pytest.raises(FileNotFoundError):
        pet_module.Pet(assets=tmp_path)


def test_work_hides_answer_bubble_but_keeps_question(pet):
    pet.show()
    pet.say("Готово")
    pet.set_status("working")
    assert not pet.bubble.isVisible()
    pet.ask("Отправить?")
    pet.set_status("working")
    assert pet.bubble.isVisible() and pet.bubble.asking


# --- гардероб ---
def test_look_rules():
    from kai_pet.pet import change_look, look_id, normalize_look
    assert normalize_look({"kind": "dragon", "color": "plaid", "acc": ["jetpack", "scarf"]}) == \
        {"kind": "cat", "color": "gray", "acc": ["scarf"]}
    look = change_look(change_look({}, {"wear": "hat"}), {"wear": "crown"})
    assert look["acc"] == ["crown"]                       # на голове одна вещь
    look = change_look(look, {"wear": "glasses"})
    assert look_id(look) == "cat-gray-crown+glasses"
    assert change_look(look, {"remove": "all"})["acc"] == []
    assert change_look(look, {"reset": True}) == {"kind": "cat", "color": "gray", "acc": []}


def test_accessories_combine():
    from kai_pet.pet import normalize_look
    acc = lambda *items: normalize_look({"acc": list(items)})["acc"]   # noqa: E731
    assert acc("hat", "bow", "headphones", "scarf", "bowtie", "glasses", "umbrella", "tshirt", "cape") == \
        sorted(["hat", "bow", "headphones", "scarf", "bowtie", "glasses", "umbrella", "tshirt", "cape"])
    assert acc("hat", "flowers", "glasses", "sunglasses", "tshirt", "hoodie") == ["flowers", "hoodie", "sunglasses"]
    assert acc("bow", "headphones", "cape", "hoodie", "scarf", "shark") == ["scarf", "shark"]   # костюм закрывает
    assert acc("shark", "scarf", "bow") == ["bow", "scarf"]                # а бантик снимает костюм


def test_command_changes_look(pet, monkeypatch):
    started = []
    monkeypatch.setattr(pet, "_start_export", lambda look, announce: started.append(look))
    assert pet.command("надень шарф")
    assert started and started[0]["acc"] == ["scarf"] and pet.look["acc"] == []   # пока готовится — старый образ
    from kai_pet.pet import load_state
    assert load_state()["look"]["acc"] == ["scarf"]       # образ запомнен


def test_export_done_and_failure(pet, tmp_path, monkeypatch):
    import shutil as sh
    monkeypatch.setattr(pet, "base", tmp_path)
    look = {"kind": "bear", "color": "sky", "acc": []}
    tmp = tmp_path / "looks" / "bear-sky-none.tmp"
    (tmp / "frames" / "idle").mkdir(parents=True)
    for f in sorted((pet_module.ASSETS / "frames" / "idle").glob("*.png"))[:2]:
        sh.copy(f, tmp / "frames" / "idle")
    pet._export, pet._export_look = MagicMock(), look
    pet._export_done(look, tmp, 0, True)
    assert (tmp_path / "looks" / "bear-sky-none").is_dir() and pet.look == look
    pet._tick()
    bad = tmp_path / "looks" / "fox-mint-none.tmp"
    bad.mkdir()
    pet._export = MagicMock()
    pet._export.readAllStandardError.return_value = b"boom"
    pet._export_done({"kind": "fox", "color": "mint", "acc": []}, bad, 1, True)
    assert not bad.exists() and pet.look == look and "Не получилось" in pet.bubble.text.text()


def test_broken_state_file_is_ignored(tmp_path, monkeypatch):
    from kai_pet.pet import load_state, save_state
    monkeypatch.setenv("KAI_PET_STATE", str(tmp_path / "s.json"))
    (tmp_path / "s.json").write_text("{битый", encoding="utf-8")
    assert load_state() == {}
    save_state("look", {"kind": "fox"})
    assert load_state()["look"] == {"kind": "fox"}


def test_look_holds_direction_at_sector_borders():
    """Курсор у границы двух направлений: Кай не дёргается туда-сюда, держит прежний взгляд."""
    import math
    r = 380
    edge = math.tau / 32                                   # ровно между look_a00 и look_a01
    x, y = 300 * math.cos(edge + 0.01), 300 * math.sin(edge + 0.01)
    assert look_at(x, y, r, 75) == "look_a01"              # без памяти — ближайший сектор
    assert look_at(x, y, r, 75, prev="look_a00") == "look_a00"   # с памятью — держит прежний
    assert look_at(0, 300, r, 75, prev="look_a00") == "look_a04"  # далеко ушёл — поворачивается
    assert look_at(400, 0, r, 75, prev="look_a00") == "look_a00"  # чуть за радиусом — ещё смотрит
    assert look_at(400, 0, r, 75) is None


def test_mood_drifts_by_itself(pet, monkeypatch):
    """Ничего не происходит — Кай сам меняет настроение, но не сразу после запуска."""
    monkeypatch.setattr(pet, "_cursor", lambda: QPoint(-5000, -5000))
    monkeypatch.setattr(pet_module.random, "choices", lambda names, weights: ["calm"])
    hour = 12
    assert pet._drift_mood(hour) is None                   # первые минуты — обычный
    pet._drift = ("idle", 0.0)                             # время пришло
    assert pet._drift_mood(hour) == "calm"
    assert pet._drift[1] > pet_module.time.monotonic() + 100   # и держится минуты, а не кадр


def test_frames_play_at_their_own_speed(pet):
    files, fps = pet._files("robot")
    assert files and fps == 12                             # робот — 12 к/с, как задумано в kai.js
    assert pet._files("robot") is pet._files("robot")      # диск не перечитывается на каждом кадре


def test_frames_blend_smoothly_between_neighbours(pet):
    """Между соседними кадрами — смешивание: картинка меняется плавно, а не скачком."""
    pet._tick()
    frames, fps = pet._frames(pet.shown)
    pet._anim_t0 = pet_module.time.monotonic() - 2.5 / fps       # ровно между 2-м и 3-м кадром
    pet._tick()
    assert pet._pix is frames[2] and pet._next_pix is frames[3] and 0.4 < pet._mix < 0.6
    img = pet._composite()
    assert img is not None and not img.isNull()
    assert pet_module.frame_ms() <= 17                             # не реже 60 раз в секунду


def test_blend_keeps_full_brightness():
    """Регресс: смешивание соседних кадров не должно делать Кая бледнее (было −25% — «моргал»)."""
    from PySide6.QtGui import QColor, QImage, QPixmap
    from kai_pet.pet import mix_into
    a = QPixmap(8, 8)
    a.fill(QColor(200, 120, 90, 255))
    buf = QImage(8, 8, QImage.Format_ARGB32_Premultiplied)
    for k in (0.1, 0.3, 0.5, 0.7, 0.9):
        assert mix_into(buf, a, a, k).pixelColor(4, 4).alpha() >= 253


def test_hidden_kai_keeps_quiet(pet):
    """Кая спрятали — его подсказки и реплики не всплывают облачком на пустом месте."""
    pet.show()
    pet.speak("Пора размяться!")
    assert pet.bubble.isVisible()
    pet.bubble.hide()
    pet.hide()
    pet.speak("Пора размяться!")
    assert not pet.bubble.isVisible()


def test_kai_sings_along_when_a_line_is_playing(pet, monkeypatch):
    """Под музыку: звучит строка песни — подпевает, между строками — танцует."""
    monkeypatch.setattr(pet, "_cursor", lambda: QPoint(-5000, -5000))
    pet.music = True
    assert pet.current() in pet_module.DANCES
    pet.singing = True
    assert pet.current() == "sing"
    pet.music = pet.singing = False

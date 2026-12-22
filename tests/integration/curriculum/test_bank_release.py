"""A bank release is deliberate, repeatable and separate from the demo importer."""

from collections import Counter

import pytest
from aristotle_backend import bank_release
from aristotle_backend.db import CurriculumPoint, Question, StandardQuestion, SystemSetting
from aristotle_backend.practice_bank import practice_demo
from aristotle_backend.publication_access import readiness
from sqlalchemy import func, select

from .helpers import task
from .test_demo_practice import responses, submit_bank


def count(db, table):
    return db.scalar(select(func.count()).select_from(table))


def test_release_validates_digest_without_touching_database(monkeypatch, capsys):
    monkeypatch.setenv("ARISTOTLE_ENV", "production")
    monkeypatch.setenv("ARISTOTLE_DATABASE_URL", "sqlite:///unused.db")
    bank_release.main([])
    # Published 408-course-v1 must still match existing receipts after resource IDs change.
    digest = bank_release.release_id(bank_release.load_bank())
    assert digest == "145862e916c2ce8a4bc9e0e9e35cfc5fcabfdaafafa80e7a6869a6f749d55629"
    assert digest in capsys.readouterr().out
    with pytest.raises(SystemExit) as exc:
        bank_release.main(["--apply", "wrong"])
    assert exc.value.code == 2 and "摘要" in capsys.readouterr().err
    with pytest.raises(RuntimeError, match="disabled"):
        practice_demo()


def test_course_release_is_repeatable_and_retains_source_status(app, client, login, monkeypatch):
    sessions = app.state.sessions
    bank = bank_release.load_bank()
    digest = bank_release.release_id(bank)
    monkeypatch.setattr(
        bank_release, "database_url", lambda: app.state.engine.url.render_as_string(hide_password=False)
    )
    with sessions() as db:
        before = count(db, Question)
    bank_release.main(["--apply", digest])
    h = login()
    paper = task(client, h, "DS-basics")
    assert len(paper["questions"]) == 12
    assert all(q["dataset"] == bank_release.DATASET for q in paper["questions"])
    assert all("pending_review" in q["source"]["title"] for q in paper["questions"])
    with sessions.begin() as db:
        assert bank_release.publish(db, bank, digest)["inserted"] == 0
        assert count(db, Question) == before + 4872
        assert count(db, StandardQuestion) == 4872
        assert all(item["all_allocations_ready"] for item in readiness(db)["items"])
        assert Counter(p.data["preset_set"]["version"] for p in db.scalars(select(CurriculumPoint))) == {
            3: 202,
            4: 1,
        }
        record = db.get(SystemSetting, bank_release.RECEIPT).data
        assert record["digest"] == digest and record["pending_review"] == 4872
    assert task(client, h, "DS-basics")["id"] == paper["id"]
    submit_bank(client, h, paper, responses(sessions, paper))


def test_changes_and_unrelated_catalog_fail_closed(curriculum, app):
    bank = bank_release.load_bank()
    digest = bank_release.release_id(bank)
    with pytest.raises(ValueError, match="目录"):
        with app.state.sessions.begin() as db:
            bank_release.publish(db, bank, digest)
    bank.questions[0]["stem"] += "改动"
    with pytest.raises(ValueError, match="摘要"):
        with app.state.sessions.begin() as db:
            bank_release.publish(db, bank, digest)
    with app.state.sessions() as db:
        assert db.get(CurriculumPoint, "root")
        assert not db.get(SystemSetting, bank_release.RECEIPT)


def test_release_rolls_back_question_writes_if_catalog_rejects(app, monkeypatch):
    bank = bank_release.load_bank()
    digest = bank_release.release_id(bank)

    def reject(db, body):
        assert count(db, Question) >= 4872
        raise ValueError("拒绝发布")

    monkeypatch.setattr(bank_release, "publish_curriculum", reject)
    with pytest.raises(ValueError, match="拒绝发布"):
        with app.state.sessions.begin() as db:
            bank_release.publish(db, bank, digest)
    with app.state.sessions() as db:
        assert not db.scalar(select(Question).where(Question.dataset == bank_release.DATASET))
        assert not db.get(SystemSetting, bank_release.RECEIPT)

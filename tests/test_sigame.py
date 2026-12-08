"""Testes unitários e de integração da API SIGAME (multiusuário)."""

from __future__ import annotations

from datetime import date, timedelta

import pytest
from fastapi.testclient import TestClient

from app.calculations import calculate_grade_summary, haversine_meters
from app.curriculum import FATEC_FRANCA_CAMPUS
from app.database import init_db
from app.main import app

INVITE = "TURMA-TESTE"


@pytest.fixture()
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("SIGAME_DB_PATH", str(tmp_path / "test_sigame.db"))
    monkeypatch.setenv("SIGAME_INVITE_CODE", INVITE)
    init_db()
    with TestClient(app) as c:
        yield c


def register(client: TestClient, name: str, email: str) -> dict[str, str]:
    resp = client.post(
        "/api/auth/register",
        json={
            "student_name": name,
            "personal_email": email,
            "password": "senha123",
            "invite_code": INVITE,
        },
    )
    assert resp.status_code == 201, resp.text
    return {"Authorization": f"Bearer {resp.json()['token']}"}


def subject_id_by_code(client: TestClient, headers: dict[str, str], code: str) -> int:
    subjects = client.get("/api/subjects", headers=headers).json()["subjects"]
    return next(s["id"] for s in subjects if s["code"] == code)


# --- Cálculos -------------------------------------------------------------

def test_grade_calculation_needed_in_second_bimestre():
    summary = calculate_grade_summary(grade_b1=4.5, grade_b2=None)
    assert summary.needed_grade == 7.5
    assert summary.target_bimestre == 2
    assert "Nesse 2º bimestre você precisa tirar 7.50" in summary.message


def test_grade_calculation_with_attendance_bonus():
    summary = calculate_grade_summary(grade_b1=5.0, grade_b2=None, attendance_bonus=0.5)
    assert summary.needed_grade == 6.0
    assert summary.bonus_total == 0.5


def test_grade_calculation_final_approved():
    summary = calculate_grade_summary(grade_b1=6.0, grade_b2=6.0, attendance_bonus=0.5)
    assert summary.current_average == 6.5
    assert summary.status == "aprovado"


def test_haversine_distance_fatec_franca():
    lat, lng = FATEC_FRANCA_CAMPUS["latitude"], FATEC_FRANCA_CAMPUS["longitude"]
    assert haversine_meters(lat, lng, lat, lng) == 0.0
    assert 900 < haversine_meters(lat, lng, lat + 0.01, lng) < 1300


# --- Autenticação ---------------------------------------------------------

def test_requires_login(client: TestClient):
    assert client.get("/api/subjects").status_code == 401
    assert client.get("/api/profile").status_code == 401


def test_register_wrong_invite_code(client: TestClient):
    resp = client.post(
        "/api/auth/register",
        json={"student_name": "Intruso", "personal_email": "x@x.com", "password": "senha123", "invite_code": "errado"},
    )
    assert resp.status_code == 403


def test_register_login_logout_and_duplicate_email(client: TestClient):
    register(client, "Renato", "renato@gmail.com")
    dup = client.post(
        "/api/auth/register",
        json={"student_name": "Outro", "personal_email": "RENATO@gmail.com", "password": "senha123", "invite_code": INVITE},
    )
    assert dup.status_code == 409

    assert client.post("/api/auth/login", json={"email": "renato@gmail.com", "password": "errada"}).status_code == 401
    ok = client.post("/api/auth/login", json={"email": "Renato@Gmail.com", "password": "senha123"})
    assert ok.status_code == 200
    headers = {"Authorization": f"Bearer {ok.json()['token']}"}
    assert client.get("/api/profile", headers=headers).json()["student_name"] == "Renato"

    assert client.post("/api/auth/logout", headers=headers).status_code == 200
    assert client.get("/api/profile", headers=headers).status_code == 401


def test_profile_email_linking(client: TestClient):
    h = register(client, "Renato", "renato@gmail.com")
    resp = client.put(
        "/api/profile",
        headers=h,
        json={
            "student_name": "Renato Silva",
            "personal_email": "renato@gmail.com",
            "institutional_email": "renato.silva@fatec.sp.gov.br",
            "current_semester": 2,
        },
    )
    assert resp.status_code == 200
    assert resp.json()["institutional_domain_ok"] is True
    # Login também funciona com o e-mail institucional
    login = client.post("/api/auth/login", json={"email": "renato.silva@fatec.sp.gov.br", "password": "senha123"})
    assert login.status_code == 200


# --- Turma compartilhada --------------------------------------------------

def test_shared_subjects_and_individual_grades(client: TestClient):
    ana = register(client, "Ana", "ana@gmail.com")
    bruno = register(client, "Bruno", "bruno@gmail.com")

    assert client.post("/api/subjects/sync-curriculum", headers=ana, json={"semester": 1}).json()["inserted"] == 7
    assert client.post("/api/subjects/sync-curriculum", headers=bruno, json={"semester": 1}).json()["inserted"] == 7

    sid_ana = subject_id_by_code(client, ana, "IAL002")
    sid_bruno = subject_id_by_code(client, bruno, "IAL002")
    assert sid_ana == sid_bruno  # mesma disciplina compartilhada

    client.put(f"/api/subjects/{sid_ana}/grades", headers=ana, json={"grade_b1": 4.0, "attendance_bonus": 0.5})
    ana_subj = next(s for s in client.get("/api/subjects", headers=ana).json()["subjects"] if s["id"] == sid_ana)
    bruno_subj = next(s for s in client.get("/api/subjects", headers=bruno).json()["subjects"] if s["id"] == sid_bruno)

    assert ana_subj["grade_summary"]["needed_grade"] == 7.0
    assert bruno_subj["grade_b1"] is None  # notas são individuais
    assert ana_subj["classmates_count"] == 2


def test_classmates_share_assessments_only_when_enrolled(client: TestClient):
    ana = register(client, "Ana", "ana@gmail.com")
    bruno = register(client, "Bruno", "bruno@gmail.com")
    carla = register(client, "Carla", "carla@gmail.com")

    client.post("/api/subjects/sync-curriculum", headers=ana, json={"semester": 1, "codes": ["IAL002"]})
    client.post("/api/subjects/sync-curriculum", headers=bruno, json={"semester": 1, "codes": ["IAL002"]})
    client.post("/api/subjects/sync-curriculum", headers=carla, json={"semester": 1, "codes": ["MMD001"]})
    sid = subject_id_by_code(client, ana, "IAL002")

    in_2_days = (date.today() + timedelta(days=2)).isoformat()
    created = client.post(
        "/api/assessments",
        headers=ana,
        json={"subject_id": sid, "kind": "prova", "title": "P1 Algoritmos", "due_date": in_2_days},
    )
    assert created.status_code == 201
    aid = created.json()["id"]
    assert created.json()["created_by_name"] == "Ana"

    # Bruno (matriculado) vê a prova e recebe alerta
    bruno_list = client.get("/api/assessments", headers=bruno).json()["assessments"]
    assert [a["title"] for a in bruno_list] == ["P1 Algoritmos"]
    assert bruno_list[0]["is_owner"] is False
    assert client.get("/api/notifications", headers=bruno).json()["counts"]["due_3_days"] == 1

    # Bruno também pode adicionar datas
    in_5_days = (date.today() + timedelta(days=5)).isoformat()
    r = client.post(
        "/api/assessments",
        headers=bruno,
        json={"subject_id": sid, "kind": "atividade", "title": "Lista 2", "due_date": in_5_days},
    )
    assert r.status_code == 201

    # Duplicada é bloqueada
    dup = client.post(
        "/api/assessments",
        headers=bruno,
        json={"subject_id": sid, "kind": "prova", "title": "p1 algoritmos", "due_date": in_2_days},
    )
    assert dup.status_code == 409

    # Carla (não matriculada) não vê nem consegue adicionar
    assert client.get("/api/assessments", headers=carla).json()["count"] == 0
    forbidden = client.post(
        "/api/assessments",
        headers=carla,
        json={"subject_id": sid, "kind": "prova", "title": "Falsa", "due_date": in_2_days},
    )
    assert forbidden.status_code == 403

    # Bruno não pode editar/excluir a prova da Ana
    assert client.delete(f"/api/assessments/{aid}", headers=bruno).status_code == 403
    assert client.patch(f"/api/assessments/{aid}", headers=bruno, json={"title": "Hack"}).status_code == 403

    # Concluir é individual
    assert client.patch(f"/api/assessments/{aid}", headers=bruno, json={"completed": True}).json()["completed"] is True
    ana_item = next(a for a in client.get("/api/assessments", headers=ana).json()["assessments"] if a["id"] == aid)
    assert ana_item["completed"] is False

    # Ana pode excluir a própria
    assert client.delete(f"/api/assessments/{aid}", headers=ana).status_code == 200


def test_gps_attendance_is_individual(client: TestClient):
    ana = register(client, "Ana", "ana@gmail.com")
    bruno = register(client, "Bruno", "bruno@gmail.com")
    client.post("/api/subjects/sync-curriculum", headers=ana, json={"semester": 1, "codes": ["IAL002"]})
    client.post("/api/subjects/sync-curriculum", headers=bruno, json={"semester": 1, "codes": ["IAL002"]})
    sid = subject_id_by_code(client, ana, "IAL002")

    ok = client.post(
        "/api/attendance/checkin",
        headers=ana,
        json={"subject_id": sid, "latitude": FATEC_FRANCA_CAMPUS["latitude"], "longitude": FATEC_FRANCA_CAMPUS["longitude"]},
    )
    assert ok.json()["accepted"] is True and ok.json()["verified_gps"] is True

    far = client.post(
        "/api/attendance/checkin",
        headers=ana,
        json={"subject_id": sid, "latitude": FATEC_FRANCA_CAMPUS["latitude"] + 0.05, "longitude": FATEC_FRANCA_CAMPUS["longitude"]},
    )
    assert far.json()["accepted"] is False

    assert client.get("/api/attendance", headers=ana).json()["count"] == 1
    assert client.get("/api/attendance", headers=bruno).json()["count"] == 0


def test_leave_subject_keeps_shared_dates(client: TestClient):
    ana = register(client, "Ana", "ana@gmail.com")
    bruno = register(client, "Bruno", "bruno@gmail.com")
    client.post("/api/subjects/sync-curriculum", headers=ana, json={"semester": 1, "codes": ["IAL002"]})
    client.post("/api/subjects/sync-curriculum", headers=bruno, json={"semester": 1, "codes": ["IAL002"]})
    sid = subject_id_by_code(client, ana, "IAL002")
    due = (date.today() + timedelta(days=10)).isoformat()
    client.post("/api/assessments", headers=ana, json={"subject_id": sid, "kind": "trabalho", "title": "TG", "due_date": due})

    assert client.delete(f"/api/subjects/{sid}", headers=ana).status_code == 200
    assert client.get("/api/subjects", headers=ana).json()["count"] == 0
    assert client.get("/api/assessments", headers=bruno).json()["count"] == 1


def test_ics_with_token_query(client: TestClient):
    ana = register(client, "Ana", "ana@gmail.com")
    token = ana["Authorization"].split(" ", 1)[1]
    client.post("/api/subjects/sync-curriculum", headers=ana, json={"semester": 1, "codes": ["IAL002"]})
    sid = subject_id_by_code(client, ana, "IAL002")
    due = (date.today() + timedelta(days=4)).isoformat()
    client.post("/api/assessments", headers=ana, json={"subject_id": sid, "kind": "prova", "title": "P2", "due_date": due})

    resp = client.get(f"/api/calendar.ics?token={token}")
    assert resp.status_code == 200
    assert "TRIGGER:-P3D" in resp.text and "P2" in resp.text

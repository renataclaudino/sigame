"""Aplicação principal FastAPI do SIGAME (FATEC Franca — ADS) — versão multiusuário."""

from __future__ import annotations

import sqlite3
from contextlib import asynccontextmanager
from dataclasses import asdict
from datetime import date, datetime, timezone
from pathlib import Path
from typing import Annotated, Any

from fastapi import Depends, FastAPI, HTTPException, Query
from fastapi.responses import FileResponse, PlainTextResponse
from fastapi.staticfiles import StaticFiles

from app.auth import (
    create_session,
    delete_session,
    get_current_user,
    get_invite_code,
    hash_password,
    verify_password,
)
from app.calculations import (
    calculate_attendance_stats,
    calculate_grade_summary,
    haversine_meters,
)
from app.curriculum import FATEC_FRANCA_CAMPUS, get_curriculum_by_semester
from app.database import get_connection, init_db
from app.schemas import (
    AbsenceRequest,
    AssessmentCreate,
    AssessmentUpdate,
    AttendanceCheckinRequest,
    LoginRequest,
    ProfileUpdate,
    RegisterRequest,
    SubjectCreate,
    SubjectGradesUpdate,
    SyncCurriculumRequest,
)

STATIC_DIR = Path(__file__).resolve().parent.parent / "static"

CurrentUser = Annotated[dict[str, Any], Depends(get_current_user)]


@asynccontextmanager
async def lifespan(_: FastAPI):
    init_db()
    yield


app = FastAPI(
    title="SIGAME — FATEC Franca ADS",
    description="Sistema Integrado de Gestão Acadêmica e Monitoramento Estudantil — FATEC Franca (ADS).",
    version="2.0.0",
    lifespan=lifespan,
)

app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _public_user(row: sqlite3.Row | dict[str, Any]) -> dict[str, Any]:
    user = dict(row)
    user.pop("password_hash", None)
    user.pop("_token", None)
    user["notify_personal_email"] = bool(user["notify_personal_email"])
    user["notify_institutional_email"] = bool(user["notify_institutional_email"])
    user["institutional_domain_ok"] = user["institutional_email"].lower().endswith(
        ("@fatec.sp.gov.br", "@cps.sp.gov.br")
    )
    return user


def _require_enrollment(conn: sqlite3.Connection, user_id: int, subject_id: int) -> sqlite3.Row:
    row = conn.execute(
        """
        SELECT s.*, e.id AS enrollment_id, e.grade_b1, e.grade_b2, e.weight_b1, e.weight_b2,
               e.attendance_bonus, e.other_bonus, e.target_average, e.grade_notes
        FROM enrollments e
        JOIN subjects s ON s.id = e.subject_id
        WHERE e.user_id = ? AND e.subject_id = ?
        """,
        (user_id, subject_id),
    ).fetchone()
    if row is None:
        subject_exists = conn.execute(
            "SELECT 1 FROM subjects WHERE id = ?", (subject_id,)
        ).fetchone()
        if subject_exists is None:
            raise HTTPException(status_code=404, detail="Matéria não encontrada.")
        raise HTTPException(
            status_code=403,
            detail="Você não está matriculado nessa disciplina.",
        )
    return row


_ASSESSMENT_SELECT = """
    SELECT a.*, s.code AS subject_code, s.name AS subject_name, s.semester AS subject_semester,
           u.student_name AS created_by_name,
           CASE WHEN c.user_id IS NULL THEN 0 ELSE 1 END AS completed
    FROM assessments a
    JOIN subjects s ON s.id = a.subject_id
    JOIN enrollments e ON e.subject_id = a.subject_id AND e.user_id = :uid
    LEFT JOIN users u ON u.id = a.created_by
    LEFT JOIN assessment_completions c ON c.assessment_id = a.id AND c.user_id = :uid
"""


def _decorate_assessment(row: sqlite3.Row, user_id: int, today: date) -> dict[str, Any]:
    item = dict(row)
    item["completed"] = bool(item["completed"])
    item["is_owner"] = item["created_by"] == user_id
    item["created_by_name"] = item.get("created_by_name") or "Ex-aluno"
    item["days_until"] = (date.fromisoformat(item["due_date"]) - today).days
    return item


def _fetch_assessments(
    conn: sqlite3.Connection,
    user_id: int,
    subject_id: int | None = None,
    only_pending: bool = False,
    assessment_id: int | None = None,
    today: date | None = None,
) -> list[dict[str, Any]]:
    today = today or date.today()
    query = _ASSESSMENT_SELECT + " WHERE 1=1"
    params: dict[str, Any] = {"uid": user_id}
    if subject_id is not None:
        query += " AND a.subject_id = :sid"
        params["sid"] = subject_id
    if assessment_id is not None:
        query += " AND a.id = :aid"
        params["aid"] = assessment_id
    if only_pending:
        query += " AND c.user_id IS NULL"
    query += " ORDER BY completed ASC, a.due_date ASC, a.due_time ASC"
    return [_decorate_assessment(r, user_id, today) for r in conn.execute(query, params).fetchall()]


def _subject_payload(conn: sqlite3.Connection, user_id: int, row: sqlite3.Row) -> dict[str, Any]:
    subject = dict(row)
    subject_id = subject["id"]

    counts = conn.execute(
        """
        SELECT
            SUM(CASE WHEN status = 'present' THEN 1 ELSE 0 END) AS attended_count,
            SUM(CASE WHEN status = 'absent' THEN 1 ELSE 0 END) AS absences_count,
            SUM(CASE WHEN status = 'present' AND verified_gps = 1 THEN 1 ELSE 0 END) AS gps_verified_count
        FROM attendance_logs
        WHERE subject_id = ? AND user_id = ?
        """,
        (subject_id, user_id),
    ).fetchone()
    attended = int(counts["attended_count"] or 0)
    absences = int(counts["absences_count"] or 0)
    gps_verified = int(counts["gps_verified_count"] or 0)

    classmates = [
        r["student_name"]
        for r in conn.execute(
            """
            SELECT u.student_name FROM enrollments e
            JOIN users u ON u.id = e.user_id
            WHERE e.subject_id = ?
            ORDER BY u.student_name COLLATE NOCASE
            """,
            (subject_id,),
        ).fetchall()
    ]

    grade_summary = calculate_grade_summary(
        grade_b1=subject["grade_b1"],
        grade_b2=subject["grade_b2"],
        weight_b1=subject["weight_b1"],
        weight_b2=subject["weight_b2"],
        attendance_bonus=subject["attendance_bonus"],
        other_bonus=subject["other_bonus"],
        target_average=subject["target_average"],
    )
    attendance_stats = calculate_attendance_stats(
        total_classes=subject["total_classes"],
        max_absences=subject["max_absences"],
        attended_count=attended,
        absences_count=absences,
    )

    return {
        **subject,
        "classmates": classmates,
        "classmates_count": len(classmates),
        "grade_summary": asdict(grade_summary),
        "attendance": {
            "attended_count": attended,
            "absences_count": absences,
            "gps_verified_count": gps_verified,
            **attendance_stats,
        },
        "assessments": _fetch_assessments(conn, user_id, subject_id=subject_id),
    }


def _enroll(conn: sqlite3.Connection, user_id: int, subject_id: int) -> bool:
    cur = conn.execute(
        "INSERT OR IGNORE INTO enrollments (user_id, subject_id) VALUES (?, ?)",
        (user_id, subject_id),
    )
    return cur.rowcount > 0


def _get_or_create_subject(conn: sqlite3.Connection, user_id: int, item: dict[str, Any]) -> int:
    existing = conn.execute(
        "SELECT id FROM subjects WHERE code = ? AND semester = ?",
        (item["code"], item["semester"]),
    ).fetchone()
    if existing:
        return int(existing["id"])
    cur = conn.execute(
        """
        INSERT INTO subjects (code, name, semester, hours, total_classes, max_absences,
                              professor, schedule_info, created_by)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            item["code"],
            item["name"],
            item["semester"],
            item["hours"],
            item["total_classes"],
            item["max_absences"],
            item.get("professor", ""),
            item.get("schedule_info", ""),
            user_id,
        ),
    )
    return int(cur.lastrowid)


# ---------------------------------------------------------------------------
# Arquivos estáticos e rotas públicas
# ---------------------------------------------------------------------------

@app.get("/")
def serve_home() -> FileResponse:
    return FileResponse(STATIC_DIR / "index.html")


@app.get("/sw.js")
def serve_service_worker() -> FileResponse:
    return FileResponse(STATIC_DIR / "sw.js", media_type="application/javascript")


@app.get("/manifest.webmanifest")
def serve_manifest() -> FileResponse:
    return FileResponse(STATIC_DIR / "manifest.webmanifest", media_type="application/manifest+json")


@app.get("/api/health")
def health_check() -> dict[str, str]:
    return {"status": "ok", "app": "SIGAME", "campus": FATEC_FRANCA_CAMPUS["short_name"]}


@app.get("/api/campus")
def get_campus_info() -> dict[str, Any]:
    return FATEC_FRANCA_CAMPUS


@app.get("/api/curriculum")
def list_curriculum(semester: int | None = Query(default=None, ge=1, le=6)) -> dict[str, Any]:
    items = get_curriculum_by_semester(semester)
    return {
        "institution": FATEC_FRANCA_CAMPUS["name"],
        "course": "Análise e Desenvolvimento de Sistemas (ADS)",
        "semester_filter": semester,
        "count": len(items),
        "subjects": items,
    }


# ---------------------------------------------------------------------------
# Autenticação
# ---------------------------------------------------------------------------

@app.post("/api/auth/register", status_code=201)
def register(payload: RegisterRequest) -> dict[str, Any]:
    if payload.invite_code.strip() != get_invite_code():
        raise HTTPException(status_code=403, detail="Código da turma inválido.")

    with get_connection() as conn:
        try:
            cur = conn.execute(
                """
                INSERT INTO users (student_name, ra, personal_email, institutional_email,
                                   password_hash, shift, current_semester)
                VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    payload.student_name.strip(),
                    payload.ra.strip(),
                    payload.personal_email.lower(),
                    payload.institutional_email.lower(),
                    hash_password(payload.password),
                    payload.shift,
                    payload.current_semester,
                ),
            )
        except sqlite3.IntegrityError:
            raise HTTPException(status_code=409, detail="Já existe uma conta com esse e-mail.")
        user_id = int(cur.lastrowid)
        token = create_session(conn, user_id)
        user = conn.execute("SELECT * FROM users WHERE id = ?", (user_id,)).fetchone()
        return {"token": token, "user": _public_user(user)}


@app.post("/api/auth/login")
def login(payload: LoginRequest) -> dict[str, Any]:
    email = payload.email.strip().lower()
    with get_connection() as conn:
        user = conn.execute(
            "SELECT * FROM users WHERE personal_email = ? OR (institutional_email <> '' AND institutional_email = ?)",
            (email, email),
        ).fetchone()
        if user is None or not verify_password(payload.password, user["password_hash"]):
            raise HTTPException(status_code=401, detail="E-mail ou senha incorretos.")
        token = create_session(conn, int(user["id"]))
        return {"token": token, "user": _public_user(user)}


@app.post("/api/auth/logout")
def logout(user: CurrentUser) -> dict[str, str]:
    with get_connection() as conn:
        delete_session(conn, user["_token"])
    return {"status": "logged_out"}


# ---------------------------------------------------------------------------
# Perfil
# ---------------------------------------------------------------------------

@app.get("/api/profile")
def get_profile(user: CurrentUser) -> dict[str, Any]:
    return _public_user(user)


@app.put("/api/profile")
def update_profile(payload: ProfileUpdate, user: CurrentUser) -> dict[str, Any]:
    with get_connection() as conn:
        try:
            conn.execute(
                """
                UPDATE users SET
                    student_name = ?, ra = ?, personal_email = ?, institutional_email = ?,
                    shift = ?, current_semester = ?, notification_mode = ?, weekly_day = ?,
                    notify_personal_email = ?, notify_institutional_email = ?,
                    campus_radius_meters = ?, updated_at = datetime('now', 'localtime')
                WHERE id = ?
                """,
                (
                    payload.student_name.strip(),
                    payload.ra.strip(),
                    payload.personal_email.lower(),
                    payload.institutional_email.lower(),
                    payload.shift,
                    payload.current_semester,
                    payload.notification_mode,
                    payload.weekly_day,
                    int(payload.notify_personal_email),
                    int(payload.notify_institutional_email),
                    payload.campus_radius_meters,
                    user["id"],
                ),
            )
        except sqlite3.IntegrityError:
            raise HTTPException(status_code=409, detail="Esse e-mail já está em uso por outro aluno.")
        row = conn.execute("SELECT * FROM users WHERE id = ?", (user["id"],)).fetchone()
        return _public_user(row)


# ---------------------------------------------------------------------------
# Disciplinas (compartilhadas) e matrículas (individuais)
# ---------------------------------------------------------------------------

@app.get("/api/subjects")
def list_subjects(
    user: CurrentUser, semester: int | None = Query(default=None, ge=1, le=6)
) -> dict[str, Any]:
    with get_connection() as conn:
        query = """
            SELECT s.*, e.id AS enrollment_id, e.grade_b1, e.grade_b2, e.weight_b1, e.weight_b2,
                   e.attendance_bonus, e.other_bonus, e.target_average, e.grade_notes
            FROM enrollments e
            JOIN subjects s ON s.id = e.subject_id
            WHERE e.user_id = ?
        """
        params: list[Any] = [user["id"]]
        if semester is not None:
            query += " AND s.semester = ?"
            params.append(semester)
        query += " ORDER BY s.semester ASC, s.name ASC"

        subjects = [_subject_payload(conn, user["id"], r) for r in conn.execute(query, params).fetchall()]
        averages = [
            s["grade_summary"]["current_average"]
            for s in subjects
            if s["grade_summary"]["current_average"] is not None
        ]
        return {
            "count": len(subjects),
            "overall_average": round(sum(averages) / len(averages), 2) if averages else None,
            "subjects": subjects,
        }


@app.post("/api/subjects/sync-curriculum")
def sync_curriculum(payload: SyncCurriculumRequest, user: CurrentUser) -> dict[str, Any]:
    catalog = get_curriculum_by_semester(payload.semester)
    if payload.codes:
        allowed = {c.strip().upper() for c in payload.codes}
        catalog = [item for item in catalog if item["code"].upper() in allowed]
    if not catalog:
        raise HTTPException(status_code=404, detail="Nenhuma disciplina encontrada para o semestre/códigos informados.")

    inserted = 0
    skipped = 0
    with get_connection() as conn:
        for item in catalog:
            subject_id = _get_or_create_subject(conn, user["id"], dict(item))
            if _enroll(conn, user["id"], subject_id):
                inserted += 1
            else:
                skipped += 1
        conn.execute(
            "UPDATE users SET current_semester = ?, updated_at = datetime('now', 'localtime') WHERE id = ?",
            (payload.semester, user["id"]),
        )

    return {
        "semester": payload.semester,
        "inserted": inserted,
        "skipped": skipped,
        "message": f"{inserted} matéria(s) adicionadas da grade ADS da FATEC Franca ({skipped} já existentes).",
    }


@app.post("/api/subjects", status_code=201)
def create_subject(payload: SubjectCreate, user: CurrentUser) -> dict[str, Any]:
    item = {
        "code": payload.code.strip().upper(),
        "name": payload.name.strip(),
        "semester": payload.semester,
        "hours": payload.hours,
        "total_classes": payload.total_classes,
        "max_absences": payload.max_absences,
        "professor": payload.professor.strip(),
        "schedule_info": payload.schedule_info.strip(),
    }
    with get_connection() as conn:
        subject_id = _get_or_create_subject(conn, user["id"], item)
        if not _enroll(conn, user["id"], subject_id):
            raise HTTPException(status_code=409, detail="Você já está matriculado nessa matéria.")
        row = _require_enrollment(conn, user["id"], subject_id)
        return _subject_payload(conn, user["id"], row)


@app.delete("/api/subjects/{subject_id}")
def leave_subject(subject_id: int, user: CurrentUser) -> dict[str, str]:
    """Remove a matrícula do aluno (a disciplina e as datas da turma continuam existindo)."""
    with get_connection() as conn:
        _require_enrollment(conn, user["id"], subject_id)
        conn.execute(
            "DELETE FROM attendance_logs WHERE user_id = ? AND subject_id = ?",
            (user["id"], subject_id),
        )
        conn.execute(
            """
            DELETE FROM assessment_completions
            WHERE user_id = ? AND assessment_id IN (SELECT id FROM assessments WHERE subject_id = ?)
            """,
            (user["id"], subject_id),
        )
        conn.execute(
            "DELETE FROM enrollments WHERE user_id = ? AND subject_id = ?",
            (user["id"], subject_id),
        )
    return {"status": "left"}


@app.put("/api/subjects/{subject_id}/grades")
def update_subject_grades(subject_id: int, payload: SubjectGradesUpdate, user: CurrentUser) -> dict[str, Any]:
    with get_connection() as conn:
        _require_enrollment(conn, user["id"], subject_id)
        conn.execute(
            """
            UPDATE enrollments SET
                grade_b1 = ?, grade_b2 = ?, weight_b1 = ?, weight_b2 = ?,
                attendance_bonus = ?, other_bonus = ?, target_average = ?, grade_notes = ?
            WHERE user_id = ? AND subject_id = ?
            """,
            (
                payload.grade_b1,
                payload.grade_b2,
                payload.weight_b1,
                payload.weight_b2,
                payload.attendance_bonus,
                payload.other_bonus,
                payload.target_average,
                payload.grade_notes.strip(),
                user["id"],
                subject_id,
            ),
        )
        # Professor e horário são informações da disciplina, compartilhadas pela turma
        if payload.professor is not None:
            conn.execute("UPDATE subjects SET professor = ? WHERE id = ?", (payload.professor.strip(), subject_id))
        if payload.schedule_info is not None:
            conn.execute("UPDATE subjects SET schedule_info = ? WHERE id = ?", (payload.schedule_info.strip(), subject_id))

        row = _require_enrollment(conn, user["id"], subject_id)
        return _subject_payload(conn, user["id"], row)


# ---------------------------------------------------------------------------
# Presença (individual)
# ---------------------------------------------------------------------------

@app.post("/api/attendance/checkin")
def checkin_gps(payload: AttendanceCheckinRequest, user: CurrentUser) -> dict[str, Any]:
    with get_connection() as conn:
        _require_enrollment(conn, user["id"], payload.subject_id)
        radius_limit = int(user["campus_radius_meters"])
        distance = haversine_meters(
            payload.latitude,
            payload.longitude,
            FATEC_FRANCA_CAMPUS["latitude"],
            FATEC_FRANCA_CAMPUS["longitude"],
        )
        within_campus = distance <= radius_limit

        if not within_campus and not payload.simulated:
            return {
                "accepted": False,
                "verified_gps": False,
                "distance_meters": distance,
                "radius_limit_meters": radius_limit,
                "message": (
                    f"Fora do raio da FATEC Franca: distância atual de {distance:.0f}m "
                    f"(limite configurado: {radius_limit}m)."
                ),
            }

        class_date = payload.class_date or date.today().isoformat()
        verified_flag = 1 if (within_campus and not payload.simulated) else 0
        notes = payload.notes.strip() or ("Check-in em modo de simulação/manual." if payload.simulated else "")

        cur = conn.execute(
            """
            INSERT INTO attendance_logs (
                user_id, subject_id, class_date, status, latitude, longitude,
                accuracy_meters, distance_meters, verified_gps, notes
            ) VALUES (?, ?, ?, 'present', ?, ?, ?, ?, ?, ?)
            """,
            (
                user["id"],
                payload.subject_id,
                class_date,
                payload.latitude,
                payload.longitude,
                payload.accuracy_meters,
                distance,
                verified_flag,
                notes,
            ),
        )
        log_row = dict(conn.execute("SELECT * FROM attendance_logs WHERE id = ?", (cur.lastrowid,)).fetchone())

    return {
        "accepted": True,
        "verified_gps": bool(verified_flag),
        "distance_meters": distance,
        "radius_limit_meters": radius_limit,
        "log": log_row,
        "message": (
            f"Presença confirmada via GPS a {distance:.0f}m da FATEC Franca!"
            if verified_flag
            else f"Presença registrada em modo manual/simulação ({distance:.0f}m do campus)."
        ),
    }


@app.post("/api/attendance/absence")
def register_absence(payload: AbsenceRequest, user: CurrentUser) -> dict[str, Any]:
    with get_connection() as conn:
        _require_enrollment(conn, user["id"], payload.subject_id)
        conn.execute(
            """
            INSERT INTO attendance_logs (user_id, subject_id, class_date, status, verified_gps, notes)
            VALUES (?, ?, ?, 'absent', 0, ?)
            """,
            (
                user["id"],
                payload.subject_id,
                payload.class_date or date.today().isoformat(),
                payload.notes.strip() or "Falta registrada",
            ),
        )
    return {"status": "recorded", "message": "Falta registrada na matéria."}


@app.get("/api/attendance")
def list_attendance(
    user: CurrentUser,
    subject_id: int | None = Query(default=None, gt=0),
    limit: int = Query(default=40, ge=1, le=200),
) -> dict[str, Any]:
    with get_connection() as conn:
        query = """
            SELECT l.*, s.code AS subject_code, s.name AS subject_name
            FROM attendance_logs l
            JOIN subjects s ON s.id = l.subject_id
            WHERE l.user_id = ?
        """
        params: list[Any] = [user["id"]]
        if subject_id is not None:
            query += " AND l.subject_id = ?"
            params.append(subject_id)
        query += " ORDER BY l.class_date DESC, l.id DESC LIMIT ?"
        params.append(limit)

        logs = []
        for r in conn.execute(query, params).fetchall():
            item = dict(r)
            item["verified_gps"] = bool(item["verified_gps"])
            logs.append(item)
        return {"count": len(logs), "logs": logs}


@app.delete("/api/attendance/{log_id}")
def delete_attendance_log(log_id: int, user: CurrentUser) -> dict[str, str]:
    with get_connection() as conn:
        cur = conn.execute("DELETE FROM attendance_logs WHERE id = ? AND user_id = ?", (log_id, user["id"]))
        if cur.rowcount == 0:
            raise HTTPException(status_code=404, detail="Registro não encontrado.")
    return {"status": "deleted"}


# ---------------------------------------------------------------------------
# Provas e atividades (compartilhadas com a turma da disciplina)
# ---------------------------------------------------------------------------

@app.get("/api/assessments")
def list_assessments(
    user: CurrentUser,
    subject_id: int | None = Query(default=None, gt=0),
    include_completed: bool = True,
) -> dict[str, Any]:
    with get_connection() as conn:
        items = _fetch_assessments(conn, user["id"], subject_id=subject_id, only_pending=not include_completed)
    return {"count": len(items), "assessments": items}


@app.post("/api/assessments", status_code=201)
def create_assessment(payload: AssessmentCreate, user: CurrentUser) -> dict[str, Any]:
    date.fromisoformat(payload.due_date)
    with get_connection() as conn:
        _require_enrollment(conn, user["id"], payload.subject_id)

        duplicate = conn.execute(
            """
            SELECT a.id, u.student_name FROM assessments a
            LEFT JOIN users u ON u.id = a.created_by
            WHERE a.subject_id = ? AND a.kind = ? AND a.due_date = ?
              AND lower(trim(a.title)) = lower(trim(?))
            """,
            (payload.subject_id, payload.kind, payload.due_date, payload.title),
        ).fetchone()
        if duplicate:
            raise HTTPException(
                status_code=409,
                detail=f"Essa data já foi cadastrada por {duplicate['student_name'] or 'um colega'}.",
            )

        cur = conn.execute(
            """
            INSERT INTO assessments (subject_id, created_by, kind, title, due_date, due_time, notes)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (
                payload.subject_id,
                user["id"],
                payload.kind,
                payload.title.strip(),
                payload.due_date,
                payload.due_time.strip(),
                payload.notes.strip(),
            ),
        )
        return _fetch_assessments(conn, user["id"], assessment_id=int(cur.lastrowid))[0]


@app.patch("/api/assessments/{assessment_id}")
def update_assessment(assessment_id: int, payload: AssessmentUpdate, user: CurrentUser) -> dict[str, Any]:
    with get_connection() as conn:
        found = _fetch_assessments(conn, user["id"], assessment_id=assessment_id)
        if not found:
            raise HTTPException(status_code=404, detail="Avaliação/atividade não encontrada.")
        existing = found[0]

        # Marcar como concluída: qualquer aluno matriculado (vale só para ele)
        if payload.completed is not None:
            if payload.completed:
                conn.execute(
                    "INSERT OR IGNORE INTO assessment_completions (user_id, assessment_id) VALUES (?, ?)",
                    (user["id"], assessment_id),
                )
            else:
                conn.execute(
                    "DELETE FROM assessment_completions WHERE user_id = ? AND assessment_id = ?",
                    (user["id"], assessment_id),
                )

        # Editar dados da data: somente quem cadastrou
        edits = payload.model_dump(exclude_unset=True, exclude={"completed"})
        if edits:
            if not existing["is_owner"]:
                raise HTTPException(
                    status_code=403,
                    detail=f"Somente {existing['created_by_name']} (quem cadastrou) pode editar essa data.",
                )
            new_due = edits.get("due_date", existing["due_date"])
            date.fromisoformat(new_due)
            conn.execute(
                """
                UPDATE assessments SET kind = ?, title = ?, due_date = ?, due_time = ?, notes = ?,
                       updated_at = datetime('now', 'localtime')
                WHERE id = ?
                """,
                (
                    edits.get("kind", existing["kind"]),
                    (edits.get("title") or existing["title"]).strip(),
                    new_due,
                    (edits.get("due_time") if edits.get("due_time") is not None else existing["due_time"]).strip(),
                    (edits.get("notes") if edits.get("notes") is not None else existing["notes"]).strip(),
                    assessment_id,
                ),
            )

        return _fetch_assessments(conn, user["id"], assessment_id=assessment_id)[0]


@app.delete("/api/assessments/{assessment_id}")
def delete_assessment(assessment_id: int, user: CurrentUser) -> dict[str, str]:
    with get_connection() as conn:
        found = _fetch_assessments(conn, user["id"], assessment_id=assessment_id)
        if not found:
            raise HTTPException(status_code=404, detail="Avaliação/atividade não encontrada.")
        if not found[0]["is_owner"]:
            raise HTTPException(
                status_code=403,
                detail=f"Somente {found[0]['created_by_name']} (quem cadastrou) pode excluir essa data.",
            )
        conn.execute("DELETE FROM assessments WHERE id = ?", (assessment_id,))
    return {"status": "deleted"}


# ---------------------------------------------------------------------------
# Notificações e calendário
# ---------------------------------------------------------------------------

@app.get("/api/notifications")
def get_notifications(user: CurrentUser, reference_date: str | None = Query(default=None)) -> dict[str, Any]:
    today = date.fromisoformat(reference_date) if reference_date is not None else date.today()
    with get_connection() as conn:
        pending = _fetch_assessments(conn, user["id"], only_pending=True, today=today)

    mode = user["notification_mode"]
    due_3_days = [a for a in pending if 0 <= a["days_until"] <= 3]
    weekly_digest = [a for a in pending if 0 <= a["days_until"] <= 7]
    overdue = [a for a in pending if a["days_until"] < 0]

    alerts: list[dict[str, Any]] = []
    if mode in ("3_days", "both"):
        for item in due_3_days:
            d = item["days_until"]
            when_label = "HOJE" if d == 0 else ("AMANHÃ" if d == 1 else f"em {d} dias")
            alerts.append(
                {
                    "trigger": "3_days",
                    "severity": "high" if d <= 1 else "medium",
                    "assessment_id": item["id"],
                    "title": f"[{item['subject_code']}] {item['kind'].upper()}: {item['title']}",
                    "body": f"{item['subject_name']} — entrega/prova {when_label} ({item['due_date']}).",
                    "days_until": d,
                    "due_date": item["due_date"],
                }
            )
    if mode in ("weekly", "both") and weekly_digest:
        alerts.append(
            {
                "trigger": "weekly",
                "severity": "info",
                "assessment_id": None,
                "title": f"Resumo Semanal SIGAME ({len(weekly_digest)} pendência(s) nos próximos 7 dias)",
                "body": "; ".join(f"{x['subject_code']} ({x['title']} em {x['due_date']})" for x in weekly_digest[:5]),
                "days_until": weekly_digest[0]["days_until"],
                "due_date": weekly_digest[0]["due_date"],
            }
        )

    recipients = []
    if user["notify_personal_email"] and user["personal_email"]:
        recipients.append(user["personal_email"])
    if user["notify_institutional_email"] and user["institutional_email"]:
        recipients.append(user["institutional_email"])

    return {
        "reference_date": today.isoformat(),
        "notification_mode": mode,
        "weekly_day": user["weekly_day"],
        "email_recipients": recipients,
        "counts": {
            "due_3_days": len(due_3_days),
            "weekly_digest": len(weekly_digest),
            "overdue": len(overdue),
            "active_alerts": len(alerts),
        },
        "due_3_days": due_3_days,
        "weekly_digest": weekly_digest,
        "overdue": overdue,
        "alerts": alerts,
    }


@app.get("/api/calendar.ics", response_class=PlainTextResponse)
def export_ics_calendar(user: CurrentUser) -> PlainTextResponse:
    """Agenda iCalendar do aluno (aceita ?token=... para abrir direto pelo link)."""
    with get_connection() as conn:
        rows = _fetch_assessments(conn, user["id"], only_pending=True)

    now_utc = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    lines = [
        "BEGIN:VCALENDAR",
        "VERSION:2.0",
        "PRODID:-//SIGAME//FATEC Franca ADS//PT-BR",
        "CALSCALE:GREGORIAN",
        "METHOD:PUBLISH",
    ]
    for r in rows:
        summary = f"[{r['subject_code']}] {r['kind'].upper()}: {r['title']}"
        desc = f"{r['subject_name']} - {r['notes']}".strip(" -")
        lines.extend(
            [
                "BEGIN:VEVENT",
                f"UID:sigame-assessment-{r['id']}@fatecfranca.local",
                f"DTSTAMP:{now_utc}",
                f"DTSTART;VALUE=DATE:{r['due_date'].replace('-', '')}",
                f"SUMMARY:{summary}",
                f"DESCRIPTION:{desc}",
                "BEGIN:VALARM",
                "TRIGGER:-P3D",
                "ACTION:DISPLAY",
                f"DESCRIPTION:Faltam 3 dias: {summary}",
                "END:VALARM",
                "BEGIN:VALARM",
                "TRIGGER:-P7D",
                "ACTION:DISPLAY",
                f"DESCRIPTION:Resumo semanal (7 dias): {summary}",
                "END:VALARM",
                "END:VEVENT",
            ]
        )
    lines.append("END:VCALENDAR")
    return PlainTextResponse(
        content="\r\n".join(lines) + "\r\n",
        media_type="text/calendar",
        headers={"Content-Disposition": 'attachment; filename="sigame-fatec-franca.ics"'},
    )

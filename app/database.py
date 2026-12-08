"""Camada de persistência SQLite do SIGAME (multiusuário — turma)."""

from __future__ import annotations

import os
import sqlite3
from contextlib import contextmanager
from pathlib import Path
from typing import Iterator

# Banco novo para a versão multiusuário (o antigo sigame.db, de usuário único, não é alterado).
DEFAULT_DB_PATH = Path(__file__).resolve().parent.parent / "sigame_turma.db"


def get_db_path() -> Path:
    env_path = os.environ.get("SIGAME_DB_PATH")
    if env_path:
        return Path(env_path)
    return DEFAULT_DB_PATH


@contextmanager
def get_connection() -> Iterator[sqlite3.Connection]:
    db_path = get_db_path()
    db_path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(db_path), check_same_thread=False, timeout=10)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON;")
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def init_db() -> None:
    """Cria as tabelas da versão multiusuário."""
    with get_connection() as conn:
        conn.execute("PRAGMA journal_mode = WAL;")
        conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS users (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                student_name TEXT NOT NULL,
                ra TEXT NOT NULL DEFAULT '',
                personal_email TEXT NOT NULL UNIQUE COLLATE NOCASE,
                institutional_email TEXT NOT NULL DEFAULT '',
                password_hash TEXT NOT NULL,
                shift TEXT NOT NULL DEFAULT 'Noturno',
                current_semester INTEGER NOT NULL DEFAULT 1,
                notification_mode TEXT NOT NULL DEFAULT 'both',
                weekly_day TEXT NOT NULL DEFAULT 'domingo',
                notify_personal_email INTEGER NOT NULL DEFAULT 1,
                notify_institutional_email INTEGER NOT NULL DEFAULT 1,
                campus_radius_meters INTEGER NOT NULL DEFAULT 300,
                created_at TEXT NOT NULL DEFAULT (datetime('now', 'localtime')),
                updated_at TEXT NOT NULL DEFAULT (datetime('now', 'localtime'))
            );

            CREATE TABLE IF NOT EXISTS sessions (
                token_hash TEXT PRIMARY KEY,
                user_id INTEGER NOT NULL,
                created_at TEXT NOT NULL,
                expires_at TEXT NOT NULL,
                FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
            );

            -- Disciplinas compartilhadas pela turma (uma linha por código + semestre)
            CREATE TABLE IF NOT EXISTS subjects (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                code TEXT NOT NULL,
                name TEXT NOT NULL,
                semester INTEGER NOT NULL DEFAULT 1,
                hours INTEGER NOT NULL DEFAULT 80,
                total_classes INTEGER NOT NULL DEFAULT 80,
                max_absences INTEGER NOT NULL DEFAULT 20,
                professor TEXT NOT NULL DEFAULT '',
                schedule_info TEXT NOT NULL DEFAULT '',
                created_by INTEGER,
                created_at TEXT NOT NULL DEFAULT (datetime('now', 'localtime')),
                UNIQUE(code, semester),
                FOREIGN KEY (created_by) REFERENCES users(id) ON DELETE SET NULL
            );

            -- Matrícula do aluno na disciplina + notas individuais
            CREATE TABLE IF NOT EXISTS enrollments (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL,
                subject_id INTEGER NOT NULL,
                grade_b1 REAL,
                grade_b2 REAL,
                weight_b1 REAL NOT NULL DEFAULT 0.5,
                weight_b2 REAL NOT NULL DEFAULT 0.5,
                attendance_bonus REAL NOT NULL DEFAULT 0.0,
                other_bonus REAL NOT NULL DEFAULT 0.0,
                target_average REAL NOT NULL DEFAULT 6.0,
                grade_notes TEXT NOT NULL DEFAULT '',
                created_at TEXT NOT NULL DEFAULT (datetime('now', 'localtime')),
                UNIQUE(user_id, subject_id),
                FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE,
                FOREIGN KEY (subject_id) REFERENCES subjects(id) ON DELETE CASCADE
            );

            CREATE TABLE IF NOT EXISTS attendance_logs (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL,
                subject_id INTEGER NOT NULL,
                class_date TEXT NOT NULL,
                status TEXT NOT NULL CHECK (status IN ('present', 'absent')),
                latitude REAL,
                longitude REAL,
                accuracy_meters REAL,
                distance_meters REAL,
                verified_gps INTEGER NOT NULL DEFAULT 0,
                notes TEXT NOT NULL DEFAULT '',
                created_at TEXT NOT NULL DEFAULT (datetime('now', 'localtime')),
                FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE,
                FOREIGN KEY (subject_id) REFERENCES subjects(id) ON DELETE CASCADE
            );

            -- Provas/atividades compartilhadas com todos os matriculados na disciplina
            CREATE TABLE IF NOT EXISTS assessments (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                subject_id INTEGER NOT NULL,
                created_by INTEGER,
                kind TEXT NOT NULL CHECK (kind IN ('prova', 'atividade', 'trabalho', 'seminario')),
                title TEXT NOT NULL,
                due_date TEXT NOT NULL,
                due_time TEXT NOT NULL DEFAULT '',
                notes TEXT NOT NULL DEFAULT '',
                created_at TEXT NOT NULL DEFAULT (datetime('now', 'localtime')),
                updated_at TEXT NOT NULL DEFAULT (datetime('now', 'localtime')),
                FOREIGN KEY (subject_id) REFERENCES subjects(id) ON DELETE CASCADE,
                FOREIGN KEY (created_by) REFERENCES users(id) ON DELETE SET NULL
            );

            -- "Concluído" é individual: cada aluno marca o seu
            CREATE TABLE IF NOT EXISTS assessment_completions (
                user_id INTEGER NOT NULL,
                assessment_id INTEGER NOT NULL,
                completed_at TEXT NOT NULL DEFAULT (datetime('now', 'localtime')),
                PRIMARY KEY (user_id, assessment_id),
                FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE,
                FOREIGN KEY (assessment_id) REFERENCES assessments(id) ON DELETE CASCADE
            );

            CREATE INDEX IF NOT EXISTS idx_enrollments_subject ON enrollments(subject_id);
            CREATE INDEX IF NOT EXISTS idx_attendance_user ON attendance_logs(user_id, subject_id);
            CREATE INDEX IF NOT EXISTS idx_assessments_subject ON assessments(subject_id, due_date);
            """
        )

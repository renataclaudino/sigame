"""Esquemas Pydantic v2 para validação das rotas da API SIGAME."""

from __future__ import annotations

from typing import Literal
from pydantic import BaseModel, Field, field_validator


NotificationMode = Literal["3_days", "weekly", "both"]
AssessmentKind = Literal["prova", "atividade", "trabalho", "seminario"]


class RegisterRequest(BaseModel):
    student_name: str = Field(min_length=2, max_length=120)
    personal_email: str = Field(min_length=5, max_length=160)
    password: str = Field(min_length=6, max_length=128)
    invite_code: str = Field(min_length=1, max_length=60)
    institutional_email: str = Field(default="", max_length=160)
    ra: str = Field(default="", max_length=30)
    shift: Literal["Matutino", "Noturno"] = "Noturno"
    current_semester: int = Field(default=1, ge=1, le=6)

    @field_validator("personal_email", "institutional_email")
    @classmethod
    def validate_email_format(cls, value: str) -> str:
        cleaned = value.strip()
        if cleaned and ("@" not in cleaned or "." not in cleaned.split("@")[-1]):
            raise ValueError("Informe um endereço de e-mail válido.")
        return cleaned


class LoginRequest(BaseModel):
    email: str = Field(min_length=3, max_length=160)
    password: str = Field(min_length=1, max_length=128)


class ProfileUpdate(BaseModel):
    student_name: str = Field(min_length=2, max_length=120)
    ra: str = Field(default="", max_length=30)
    personal_email: str = Field(min_length=5, max_length=160)
    institutional_email: str = Field(default="", max_length=160)
    shift: Literal["Matutino", "Noturno"] = "Noturno"
    current_semester: int = Field(default=1, ge=1, le=6)
    notification_mode: NotificationMode = "both"
    weekly_day: Literal[
        "domingo", "segunda", "terca", "quarta", "quinta", "sexta", "sabado"
    ] = "domingo"
    notify_personal_email: bool = True
    notify_institutional_email: bool = True
    campus_radius_meters: int = Field(default=300, ge=50, le=5000)

    @field_validator("personal_email", "institutional_email")
    @classmethod
    def validate_email_format(cls, value: str) -> str:
        cleaned = value.strip()
        if cleaned and ("@" not in cleaned or "." not in cleaned.split("@")[-1]):
            raise ValueError("Informe um endereço de e-mail válido.")
        return cleaned


class SyncCurriculumRequest(BaseModel):
    semester: int = Field(ge=1, le=6)
    codes: list[str] | None = None
    replace_semester: bool = False


class SubjectCreate(BaseModel):
    code: str = Field(min_length=2, max_length=20)
    name: str = Field(min_length=2, max_length=160)
    semester: int = Field(default=1, ge=1, le=6)
    hours: int = Field(default=80, ge=20, le=200)
    total_classes: int = Field(default=80, ge=10, le=240)
    max_absences: int = Field(default=20, ge=1, le=60)
    professor: str = Field(default="", max_length=120)
    schedule_info: str = Field(default="", max_length=120)


class SubjectGradesUpdate(BaseModel):
    grade_b1: float | None = Field(default=None, ge=0.0, le=10.0)
    grade_b2: float | None = Field(default=None, ge=0.0, le=10.0)
    weight_b1: float = Field(default=0.5, gt=0.0, le=100.0)
    weight_b2: float = Field(default=0.5, gt=0.0, le=100.0)
    attendance_bonus: float = Field(default=0.0, ge=0.0, le=5.0)
    other_bonus: float = Field(default=0.0, ge=-5.0, le=5.0)
    target_average: float = Field(default=6.0, ge=1.0, le=10.0)
    grade_notes: str = Field(default="", max_length=1000)
    professor: str | None = Field(default=None, max_length=120)
    schedule_info: str | None = Field(default=None, max_length=120)


class AttendanceCheckinRequest(BaseModel):
    subject_id: int = Field(gt=0)
    latitude: float = Field(ge=-90.0, le=90.0)
    longitude: float = Field(ge=-180.0, le=180.0)
    accuracy_meters: float | None = Field(default=None, ge=0.0)
    simulated: bool = False
    notes: str = Field(default="", max_length=300)
    class_date: str | None = None


class AbsenceRequest(BaseModel):
    subject_id: int = Field(gt=0)
    class_date: str | None = None
    notes: str = Field(default="", max_length=300)


class AssessmentCreate(BaseModel):
    subject_id: int = Field(gt=0)
    kind: AssessmentKind = "prova"
    title: str = Field(min_length=2, max_length=160)
    due_date: str = Field(pattern=r"^\d{4}-\d{2}-\d{2}$")
    due_time: str = Field(default="", max_length=10)
    notes: str = Field(default="", max_length=500)


class AssessmentUpdate(BaseModel):
    kind: AssessmentKind | None = None
    title: str | None = Field(default=None, min_length=2, max_length=160)
    due_date: str | None = Field(default=None, pattern=r"^\d{4}-\d{2}-\d{2}$")
    due_time: str | None = Field(default=None, max_length=10)
    notes: str | None = Field(default=None, max_length=500)
    completed: bool | None = None

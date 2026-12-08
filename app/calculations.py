"""Cálculos acadêmicos (média, nota necessária, frequência) e distância GPS (Haversine)."""

from __future__ import annotations

import math
from dataclasses import dataclass


@dataclass(frozen=True)
class GradeSummary:
    weighted_b1_percent: float
    weighted_b2_percent: float
    bonus_total: float
    current_average: float | None
    needed_grade: float | None
    needed_raw: float | None
    target_bimestre: int | None
    max_possible_average: float | None
    status: str
    message: str


def _normalize_weights(weight_b1: float, weight_b2: float) -> tuple[float, float]:
    w1 = weight_b1 if weight_b1 > 0 else 0.0
    w2 = weight_b2 if weight_b2 > 0 else 0.0
    total = w1 + w2
    if total <= 0:
        return 0.5, 0.5
    return w1 / total, w2 / total


def calculate_grade_summary(
    grade_b1: float | None,
    grade_b2: float | None,
    weight_b1: float = 0.5,
    weight_b2: float = 0.5,
    attendance_bonus: float = 0.0,
    other_bonus: float = 0.0,
    target_average: float = 6.0,
) -> GradeSummary:
    """Calcula a média atual e quanto o aluno precisa tirar no bimestre pendente para atingir a média alvo."""
    w1, w2 = _normalize_weights(weight_b1, weight_b2)
    bonus_total = round(max(0.0, attendance_bonus) + other_bonus, 2)
    w1_pct = round(w1 * 100, 1)
    w2_pct = round(w2 * 100, 1)

    if grade_b1 is not None and grade_b2 is not None:
        raw_avg = grade_b1 * w1 + grade_b2 * w2 + bonus_total
        final_avg = round(min(10.0, max(0.0, raw_avg)), 2)
        if final_avg >= target_average:
            status = "aprovado"
            msg = (
                f"Aprovado com média {final_avg:.2f} "
                f"(meta {target_average:.1f} atingida)."
            )
        else:
            diff = round(target_average - final_avg, 2)
            status = "exame"
            msg = (
                f"Média {final_avg:.2f} abaixo de {target_average:.1f}. "
                f"Faltaram {diff:.2f} pontos — verifique exame/P3 ou bônus de presença."
            )
        return GradeSummary(
            weighted_b1_percent=w1_pct,
            weighted_b2_percent=w2_pct,
            bonus_total=bonus_total,
            current_average=final_avg,
            needed_grade=None,
            needed_raw=None,
            target_bimestre=None,
            max_possible_average=final_avg,
            status=status,
            message=msg,
        )

    if grade_b1 is not None and grade_b2 is None:
        partial = round(min(10.0, max(0.0, grade_b1 * w1 + bonus_total)), 2)
        raw_needed = (target_average - bonus_total - (grade_b1 * w1)) / w2
        needed_clamped = round(max(0.0, raw_needed), 2)
        max_possible = round(
            min(10.0, max(0.0, grade_b1 * w1 + 10.0 * w2 + bonus_total)), 2
        )
        if raw_needed <= 0:
            status = "garantido"
            msg = (
                f"Nesse 2º bimestre você precisa tirar 0,00 para conseguir a média {target_average:.1f} "
                f"(média já garantida com seus pontos atuais!)."
            )
        elif raw_needed <= 10.0:
            status = "em_andamento"
            msg = (
                f"Nesse 2º bimestre você precisa tirar {needed_clamped:.2f} "
                f"para conseguir a média {target_average:.1f}."
            )
        else:
            status = "risco"
            msg = (
                f"Nesse 2º bimestre você precisaria tirar {raw_needed:.2f} (acima de 10,00) "
                f"para média {target_average:.1f}. Tirando 10,00 sua média chega a {max_possible:.2f}."
            )
        return GradeSummary(
            weighted_b1_percent=w1_pct,
            weighted_b2_percent=w2_pct,
            bonus_total=bonus_total,
            current_average=partial,
            needed_grade=needed_clamped,
            needed_raw=round(raw_needed, 2),
            target_bimestre=2,
            max_possible_average=max_possible,
            status=status,
            message=msg,
        )

    if grade_b1 is None and grade_b2 is not None:
        partial = round(min(10.0, max(0.0, grade_b2 * w2 + bonus_total)), 2)
        raw_needed = (target_average - bonus_total - (grade_b2 * w2)) / w1
        needed_clamped = round(max(0.0, raw_needed), 2)
        max_possible = round(
            min(10.0, max(0.0, 10.0 * w1 + grade_b2 * w2 + bonus_total)), 2
        )
        if raw_needed <= 0:
            status = "garantido"
            msg = (
                f"Nesse 1º bimestre você precisa tirar 0,00 para conseguir a média {target_average:.1f} "
                f"(média já garantida com seus pontos atuais!)."
            )
        elif raw_needed <= 10.0:
            status = "em_andamento"
            msg = (
                f"Nesse 1º bimestre você precisa tirar {needed_clamped:.2f} "
                f"para conseguir a média {target_average:.1f}."
            )
        else:
            status = "risco"
            msg = (
                f"Nesse 1º bimestre você precisaria tirar {raw_needed:.2f} (acima de 10,00) "
                f"para média {target_average:.1f}. Tirando 10,00 sua média chega a {max_possible:.2f}."
            )
        return GradeSummary(
            weighted_b1_percent=w1_pct,
            weighted_b2_percent=w2_pct,
            bonus_total=bonus_total,
            current_average=partial,
            needed_grade=needed_clamped,
            needed_raw=round(raw_needed, 2),
            target_bimestre=1,
            max_possible_average=max_possible,
            status=status,
            message=msg,
        )

    # Nenhuma nota informada ainda
    needed_avg = round(max(0.0, target_average - bonus_total), 2)
    return GradeSummary(
        weighted_b1_percent=w1_pct,
        weighted_b2_percent=w2_pct,
        bonus_total=bonus_total,
        current_average=None,
        needed_grade=needed_avg,
        needed_raw=needed_avg,
        target_bimestre=1,
        max_possible_average=10.0,
        status="sem_notas",
        message=(
            f"Informe a nota do 1º bimestre para saber exatamente quanto precisa no 2º "
            f"(meta de média {target_average:.1f})."
        ),
    )


def haversine_meters(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """Calcula a distância geodésica em metros entre duas coordenadas WGS84."""
    earth_radius_m = 6_371_000.0
    phi1 = math.radians(lat1)
    phi2 = math.radians(lat2)
    d_phi = math.radians(lat2 - lat1)
    d_lambda = math.radians(lon2 - lon1)

    a = (
        math.sin(d_phi / 2.0) ** 2
        + math.cos(phi1) * math.cos(phi2) * math.sin(d_lambda / 2.0) ** 2
    )
    c = 2.0 * math.atan2(math.sqrt(a), math.sqrt(1.0 - a))
    return round(earth_radius_m * c, 2)


def calculate_attendance_stats(
    total_classes: int,
    max_absences: int,
    attended_count: int,
    absences_count: int,
) -> dict[str, float | int | str]:
    """Calcula percentuais de frequência e faltas restantes segundo regra mínima de 75%."""
    recorded = attended_count + absences_count
    recorded_pct = round((attended_count / recorded) * 100.0, 1) if recorded > 0 else 100.0

    if total_classes > 0:
        projected_pct = round(
            max(0.0, ((total_classes - absences_count) / total_classes) * 100.0), 1
        )
    else:
        projected_pct = 100.0

    remaining_absences = max(0, max_absences - absences_count)

    if absences_count > max_absences:
        freq_status = "reprovado_falta"
    elif max_absences > 0 and absences_count >= math.ceil(max_absences * 0.75):
        freq_status = "alerta"
    else:
        freq_status = "ok"

    return {
        "recorded_classes": recorded,
        "recorded_frequency_percent": recorded_pct,
        "projected_frequency_percent": projected_pct,
        "remaining_absences": remaining_absences,
        "frequency_status": freq_status,
    }

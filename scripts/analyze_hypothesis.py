"""Анализ реальных данных пользовательского тестирования финансового трекера."""

from __future__ import annotations

import argparse
import csv
import statistics
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Iterable, List, Optional


EXPECTED_COLUMNS = (
    "participant_id",
    "transaction_time_seconds",
    "completed_without_help",
    "input_errors",
    "usability_rating",
    "would_use",
    "comment",
)

TRUE_VALUES = {"1", "true", "yes", "y", "да"}
FALSE_VALUES = {"0", "false", "no", "n", "нет"}


@dataclass(frozen=True)
class Observation:
    """Одно обезличенное наблюдение из пользовательского теста."""

    participant_id: str
    transaction_time_seconds: float
    completed_without_help: bool
    input_errors: int
    usability_rating: float
    would_use: bool


@dataclass(frozen=True)
class Metrics:
    """Агрегированные метрики реальных наблюдений."""

    participant_count: int
    median_completion_time: float
    completion_success_percentage: float
    average_usability_rating: float
    willingness_to_use_percentage: float
    average_input_errors: float


class DataValidationError(ValueError):
    """Ошибка структуры или значения в исследовательском CSV."""


def parse_boolean(value: str, field_name: str, row_number: int) -> bool:
    """Преобразовать распространённое текстовое представление в bool."""

    normalized = value.strip().lower()
    if normalized in TRUE_VALUES:
        return True
    if normalized in FALSE_VALUES:
        return False
    raise DataValidationError(
        f"Строка {row_number}: поле {field_name} должно содержать true/false."
    )


def parse_non_negative_float(value: str, field_name: str, row_number: int) -> float:
    """Прочитать конечное неотрицательное число."""

    try:
        result = float(value.strip().replace(",", "."))
    except ValueError as error:
        raise DataValidationError(
            f"Строка {row_number}: поле {field_name} должно быть числом."
        ) from error

    if result < 0 or result in (float("inf"), float("-inf")) or result != result:
        raise DataValidationError(
            f"Строка {row_number}: поле {field_name} должно быть конечным "
            "неотрицательным числом."
        )
    return result


def parse_non_negative_int(value: str, field_name: str, row_number: int) -> int:
    """Прочитать целое неотрицательное число."""

    try:
        result = int(value.strip())
    except ValueError as error:
        raise DataValidationError(
            f"Строка {row_number}: поле {field_name} должно быть целым числом."
        ) from error

    if result < 0:
        raise DataValidationError(
            f"Строка {row_number}: поле {field_name} не может быть отрицательным."
        )
    return result


def validate_header(fieldnames: Optional[Iterable[str]]) -> None:
    """Убедиться, что CSV содержит ожидаемые столбцы в заданном порядке."""

    actual = tuple(fieldnames or ())
    if actual != EXPECTED_COLUMNS:
        expected_text = ",".join(EXPECTED_COLUMNS)
        actual_text = ",".join(actual) if actual else "<заголовок отсутствует>"
        raise DataValidationError(
            "Некорректный заголовок CSV.\n"
            f"Ожидалось: {expected_text}\n"
            f"Получено: {actual_text}"
        )


def read_observations(csv_path: Path) -> List[Observation]:
    """Прочитать и проверить наблюдения, не пропуская ошибочные строки молча."""

    observations: List[Observation] = []
    participant_ids = set()

    try:
        csv_file = csv_path.open("r", encoding="utf-8-sig", newline="")
    except OSError as error:
        raise DataValidationError(
            f"Не удалось открыть файл {csv_path}: {error}"
        ) from error

    with csv_file:
        reader = csv.DictReader(csv_file)
        validate_header(reader.fieldnames)

        for row_number, row in enumerate(reader, start=2):
            if row is None:
                continue
            if None in row:
                raise DataValidationError(
                    f"Строка {row_number}: обнаружены лишние значения после comment."
                )
            if all(
                not (row.get(column) or "").strip() for column in EXPECTED_COLUMNS
            ):
                continue

            participant_id = (row["participant_id"] or "").strip()
            if not participant_id:
                raise DataValidationError(
                    f"Строка {row_number}: participant_id не должен быть пустым."
                )
            if participant_id in participant_ids:
                raise DataValidationError(
                    f"Строка {row_number}: participant_id {participant_id!r} повторяется."
                )

            completion_time = parse_non_negative_float(
                row["transaction_time_seconds"] or "",
                "transaction_time_seconds",
                row_number,
            )
            completed_without_help = parse_boolean(
                row["completed_without_help"] or "",
                "completed_without_help",
                row_number,
            )
            input_errors = parse_non_negative_int(
                row["input_errors"] or "", "input_errors", row_number
            )
            usability_rating = parse_non_negative_float(
                row["usability_rating"] or "", "usability_rating", row_number
            )
            if not 1 <= usability_rating <= 5:
                raise DataValidationError(
                    f"Строка {row_number}: usability_rating должен быть от 1 до 5."
                )
            would_use = parse_boolean(
                row["would_use"] or "", "would_use", row_number
            )

            participant_ids.add(participant_id)
            observations.append(
                Observation(
                    participant_id=participant_id,
                    transaction_time_seconds=completion_time,
                    completed_without_help=completed_without_help,
                    input_errors=input_errors,
                    usability_rating=usability_rating,
                    would_use=would_use,
                )
            )

    return observations


def calculate_metrics(observations: List[Observation]) -> Metrics:
    """Рассчитать агрегаты; список должен содержать хотя бы одно наблюдение."""

    if not observations:
        raise ValueError("Для расчёта метрик требуется хотя бы одно наблюдение.")

    count = len(observations)
    return Metrics(
        participant_count=count,
        median_completion_time=statistics.median(
            observation.transaction_time_seconds for observation in observations
        ),
        completion_success_percentage=(
            sum(observation.completed_without_help for observation in observations)
            / count
            * 100
        ),
        average_usability_rating=statistics.mean(
            observation.usability_rating for observation in observations
        ),
        willingness_to_use_percentage=(
            sum(observation.would_use for observation in observations) / count * 100
        ),
        average_input_errors=statistics.mean(
            observation.input_errors for observation in observations
        ),
    )


def format_target(is_reached: bool) -> str:
    """Вернуть читаемый статус достижения целевого значения."""

    return "цель достигнута" if is_reached else "цель не достигнута"


def print_metrics(metrics: Metrics) -> None:
    """Вывести агрегаты и сравнение ключевых метрик с целями методики."""

    print(f"Участников: {metrics.participant_count}")
    print(
        "Медианное время выполнения: "
        f"{metrics.median_completion_time:.2f} с "
        f"({format_target(metrics.median_completion_time <= 10)})"
    )
    print(
        "Выполнили без помощи: "
        f"{metrics.completion_success_percentage:.2f}% "
        f"({format_target(metrics.completion_success_percentage >= 80)})"
    )
    print(
        "Средняя оценка удобства: "
        f"{metrics.average_usability_rating:.2f} / 5 "
        f"({format_target(metrics.average_usability_rating >= 4)})"
    )
    print(
        "Готовы использовать продукт: "
        f"{metrics.willingness_to_use_percentage:.2f}% "
        f"({format_target(metrics.willingness_to_use_percentage >= 60)})"
    )
    print(f"Среднее число ошибок ввода: {metrics.average_input_errors:.2f}")


def build_argument_parser() -> argparse.ArgumentParser:
    """Создать CLI-парсер."""

    default_path = (
        Path(__file__).resolve().parents[1]
        / "research"
        / "usability_test_template.csv"
    )
    parser = argparse.ArgumentParser(
        description="Рассчитать метрики по реальным usability-наблюдениям."
    )
    parser.add_argument(
        "csv_path",
        nargs="?",
        type=Path,
        default=default_path,
        help="путь к CSV (по умолчанию research/usability_test_template.csv)",
    )
    return parser


def main() -> int:
    """Точка входа CLI."""

    args = build_argument_parser().parse_args()
    try:
        observations = read_observations(args.csv_path)
    except DataValidationError as error:
        print(f"Ошибка данных: {error}", file=sys.stderr)
        return 2

    if not observations:
        print("Нет данных для анализа.")
        print("Сначала проведите пользовательское тестирование.")
        return 0

    print_metrics(calculate_metrics(observations))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

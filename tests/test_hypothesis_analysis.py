"""Тесты анализатора только на синтетических unit-данных, не как результаты."""

from pathlib import Path

import pytest

from scripts.analyze_hypothesis import (
    Observation,
    calculate_metrics,
    read_observations,
)


def test_empty_research_template_has_no_observations():
    template = Path("research/usability_test_template.csv")

    assert read_observations(template) == []


def test_calculate_metrics_from_explicit_unit_test_values():
    observations = [
        Observation("test-1", 8.0, True, 0, 5.0, True),
        Observation("test-2", 12.0, False, 2, 3.0, False),
    ]

    metrics = calculate_metrics(observations)

    assert metrics.participant_count == 2
    assert metrics.median_completion_time == pytest.approx(10.0)
    assert metrics.completion_success_percentage == pytest.approx(50.0)
    assert metrics.average_usability_rating == pytest.approx(4.0)
    assert metrics.willingness_to_use_percentage == pytest.approx(50.0)
    assert metrics.average_input_errors == pytest.approx(1.0)

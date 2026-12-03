from unittest.mock import MagicMock

import pytest

from stats.analytics import PublisherWithHistoryStats


def test_individual_component():
    pwhs = PublisherWithHistoryStats()
    assert pwhs._assessment_new_individual_component([2, 4, 6], 5) == {
        "category_number": 2,
        "category": "very_good",
        "value": 5,  # this is always the value we pass in as the second parameter
    }
    assert pwhs._assessment_new_individual_component([2, 4, 6], 7) == {
        "category_number": 3,
        "category": "excellent",
        "value": 7,
    }
    # If the score is equal to a threshold, it gets the higher category
    assert pwhs._assessment_new_individual_component([2, 4, 6], 2) == {
        "category_number": 1,
        "category": "good",
        "value": 2,
    }
    # If thresholds are repeated, it's only possible to score above/below
    assert pwhs._assessment_new_individual_component([2, 2, 2], 1) == {
        "category_number": 0,
        "category": "needs_improvement",
        "value": 1,
    }
    assert pwhs._assessment_new_individual_component([2, 2, 2], 2) == {
        "category_number": 3,
        "category": "excellent",
        "value": 2,
    }


def test_by_component():
    pwhs = PublisherWithHistoryStats()
    pwhs._assessment_new_by_component(
        thresholds_by_component={"a": [2, 4, 6], "b": [1, 3, 3]}, scores_by_component={"a": 5, "b": 2}
    ) == {
        "components": {
            "a": {"category_number": 2, "category": "very_good", "value": 5},
            "b": {"category_number": 1, "category": "good", "value": 2},
        },
        "category_number": 1,  # This should always be equal to the lowest component category number
        "category": "good",
    }
    pwhs._assessment_new_by_component(
        thresholds_by_component={"a": [2, 4, 6], "b": [1, 3, 3]}, scores_by_component={"a": 7, "b": 3}
    ) == {
        "components": {
            "a": {"category_number": 3, "category": "excellent", "value": 7},
            "b": {"category_number": 2, "category": "very_good", "value": 3},
        },
        "category_number": 1,
        "category": "very_good",
    }


def test_comprehensiveness():
    pwhs = PublisherWithHistoryStats()
    pwhs.aggregated = {}
    pwhs.comprehensiveness_new_by_component = MagicMock(
        return_value={
            "advanced": 0.35714285714285715,
            "basic": 0.9443589743589743,
            "financials": 0.6666666666666666,
            "organisation": 0.9444444444444444,
        }
    )
    assert pwhs._assessment_new_comprehensiveness() == {
        "components": {
            "basic": {"category_number": 2, "category": "very_good", "value": 0.9443589743589743},
            "organisation": {"category_number": 3, "category": "excellent", "value": 0.9444444444444444},
            "financials": {"category_number": 1, "category": "good", "value": 0.6666666666666666},
            "advanced": {"category_number": 1, "category": "good", "value": 0.35714285714285715},
        },
        "category_number": 1,
        "category": "good",
    }


def test_coverage():
    # TODO
    # pwhs = PublisherWithHistoryStats()
    pass


@pytest.mark.parametrize(
    "frequency,assessment,reference_value_usd,iati_spending_usd",
    [
        ("Monthly", "excellent", None, None),
        ("Quarterly", "very_good", None, None),
        ("Six-Monthly", "good", None, None),
        ("Annual", "good", None, None),
        ("Annual", "good", 0, None),
        ("Annual", "good", None, 0),
        ("Less than Annual", "needs_improvement", None, None),
    ],
)
def test_timeliness_frequency(frequency, assessment, reference_value_usd, iati_spending_usd):
    pwhs = PublisherWithHistoryStats()
    pwhs.frequency = MagicMock(return_value={"frequency": frequency})
    pwhs.aggregated = {
        "coverage_dict_from_external_repo": {
            "coverage": {"reference_value_usd": reference_value_usd, "iati_spending_usd": iati_spending_usd}
        },
        "timelag": "One month",
    }
    ant = pwhs._assessment_new_timeliness()
    assert ant["components"]["frequency"]["category"] == assessment


@pytest.mark.parametrize(
    "timelag,assessment,reference_value_usd,iati_spending_usd",
    [
        ("One month", "excellent", None, None),
        ("A quarter", "very_good", None, None),
        ("Six months", "good", None, None),
        ("One year", "good", None, None),
        ("One year", "good", 0, None),
        ("One year", "good", None, 0),
        ("One year", "needs_improvement", 50_000_000, 1),
        ("One year", "needs_improvement", None, 50_000_000),
        ("One year", "needs_improvement", 100_000_000, 1),
        ("One year", "needs_improvement", None, 100_000_000),
        ("More than one year", "needs_improvement", None, None),
    ],
)
def test_timeliness_timelag(timelag, assessment, reference_value_usd, iati_spending_usd):
    pwhs = PublisherWithHistoryStats()
    pwhs.frequency = MagicMock(return_value={"frequency": "Monthly"})
    pwhs.aggregated = {
        "coverage_dict_from_external_repo": {
            "coverage": {"reference_value_usd": reference_value_usd, "iati_spending_usd": iati_spending_usd}
        },
        "timelag": timelag,
    }
    ant = pwhs._assessment_new_timeliness()
    assert ant["components"]["timelag"]["category"] == assessment


@pytest.mark.parametrize(
    "frequency,timelag,assessment,reference_value_usd,iati_spending_usd",
    [
        ("Monthly", "One month", "excellent", None, None),
        # Excellent is the 1 score where one of Monthly/One month is not sufficient
        ("Quarterly", "One month", "very_good", None, None),
        ("Monthly", "A quarter", "very_good", None, None),
        ("Quarterly", "A quarter", "very_good", None, None),
        ("Less than Annual", "A quarter", "very_good", None, None),
        ("Quarterly", "More than one year", "very_good", None, None),
        ("Six-Monthly", "Six months", "good", None, None),
        ("Less than Annual", "Six months", "good", None, None),
        ("Six-Monthly", "More than one year", "good", None, None),
        # Spending threshold shouldn't affect how these combine
        ("Less than Annual", "Six months", "good", 50_000_000, None),
        ("Six-Monthly", "More than one year", "good", 50_000_000, None),
        ("Annual", "One year", "good", None, None),
        ("Less than Annual", "One year", "good", None, None),
        ("Annual", "More than one year", "good", None, None),
        ("Annual", "One year", "needs_improvement", 50_000_000, None),
        ("Less than Annual", "One year", "needs_improvement", 50_000_000, None),
        ("Annual", "More than one year", "needs_improvement", 50_000_000, None),
        ("Less than Annual", "More than one year", "needs_improvement", None, None),
    ],
)
def test_timeliness_combined(frequency, timelag, assessment, reference_value_usd, iati_spending_usd):
    pwhs = PublisherWithHistoryStats()
    pwhs.frequency = MagicMock(return_value={"frequency": frequency})
    pwhs.aggregated = {
        "coverage_dict_from_external_repo": {
            "coverage": {"reference_value_usd": reference_value_usd, "iati_spending_usd": iati_spending_usd}
        },
        "timelag": timelag,
    }
    ant = pwhs._assessment_new_timeliness()
    assert ant["category"] == assessment


def test_availability_critical():
    pwhs = PublisherWithHistoryStats()
    pwhs.aggregated = {
        "validation_summary_precalc": {
            "error": 0,
            "warning": 1,
            "advisory": 30,
            "critical": 1,
            "documents": 149,
            "documents_with_error": 0,
            "documents_with_critical": 1,
        },
        "download_errors_by_type": {"null": 149},
    }
    assert pwhs._assessment_new_availability() == {
        "components": {
            "downloadable": {"category_number": 3, "category": "excellent", "value": True},
            "no_critical": {"category_number": 0, "category": "needs_improvement", "value": False},
            "no_error": {"category_number": 3, "category": "excellent", "value": 1.0},
        },
        "category_number": 0,
        "category": "needs_improvement",
    }


@pytest.mark.parametrize(
    "documents_with_error,category_number,category",
    [
        (0, 3, "excellent"),
        (5, 2, "very_good"),
        (10, 2, "very_good"),
        (30, 1, "good"),
        (50, 1, "good"),
        (51, 0, "needs_improvement"),
        (100, 0, "needs_improvement"),
    ],
)
def test_availability_error(documents_with_error, category_number, category):
    pwhs = PublisherWithHistoryStats()
    pwhs.aggregated = {
        "validation_summary_precalc": {
            "error": 1000,
            "warning": 1,
            "advisory": 30,
            "critical": 0,
            "documents": 100,
            "documents_with_error": documents_with_error,
            "documents_with_critical": 0,
        },
        "download_errors_by_type": {"null": 100},
    }
    assert pwhs._assessment_new_availability() == {
        "components": {
            "downloadable": {"category_number": 3, "category": "excellent", "value": True},
            "no_critical": {"category_number": 3, "category": "excellent", "value": True},
            "no_error": {
                "category_number": category_number,
                "category": category,
                "value": 1 - documents_with_error / 100,
            },
        },
        "category_number": category_number,
        "category": category,
    }


@pytest.mark.parametrize(
    "category_numbers,category_number_out,category_out",
    [
        ([3, 3, 3, 3], 3, "excellent"),
        ([3, 3, 3, 2], 2, "very_good"),
        ([1, 1, 1, 0], 1, "good"),
        ([3, 3, 0, 0], 0, "needs_improvement"),
        ([0, 1, 2, 3], 1, "good"),
        ([0, 0, 1, 3], 0, "needs_improvement"),
        ([1, 2, 1, 2], 1, "good"),
        ([0, 0, 0, 0], 0, "needs_improvement"),
        ([2, 2, 2, 3], 2, "very_good"),
    ],
)
def test_asssesment(category_numbers, category_number_out, category_out):
    pwhs = PublisherWithHistoryStats()
    pwhs._assessment_new_comprehensiveness = MagicMock(return_value={"category_number": category_numbers[0]})
    pwhs._assessment_new_coverage = MagicMock(return_value={"category_number": category_numbers[1]})
    pwhs._assessment_new_timeliness = MagicMock(return_value={"category_number": category_numbers[2]})
    pwhs._assessment_new_availability = MagicMock(return_value={"category_number": category_numbers[3]})
    assessment = pwhs.assessment_new()
    assert assessment["dimensions"]["comprehensiveness"] == {"category_number": category_numbers[0]}
    assert assessment["dimensions"]["coverage"] == {"category_number": category_numbers[1]}
    assert assessment["dimensions"]["timeliness"] == {"category_number": category_numbers[2]}
    assert assessment["dimensions"]["availability"] == {"category_number": category_numbers[3]}
    assert assessment["overall"]["category_number"] == category_number_out
    assert assessment["overall"]["category"] == category_out
    pwhs._assessment_new_comprehensiveness.assert_called_with()
    pwhs._assessment_new_coverage.assert_called_with()
    pwhs._assessment_new_timeliness.assert_called_with()
    pwhs._assessment_new_availability.assert_called_with()


def test_thresholds():
    pwhs = PublisherWithHistoryStats()
    pwhs.assessment_new_thresholds() == {
        "comprehensiveness": {
            "basic": [0.8, 0.9, 0.95],
            "financials": [0.5, 0.7, 0.9],
            "advanced": [0.0, 0.6, 0.8],
            "organisation": [0.0, 0.6, 0.75],
        },
        "availability": {
            "downloadable": [True, True, True],
            "no_critical": [True, True, True],
            "no_error": [0.5, 0.9, 1],
        },
    }

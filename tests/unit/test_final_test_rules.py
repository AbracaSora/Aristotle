"""Published 408 test-creation contract: equivalence classes and boundaries."""

import pytest
from aristotle_backend.curriculum_schemas import Rules
from pydantic import ValidationError


@pytest.mark.parametrize("count", [1, 10, 20])
def test_question_count_accepts_inclusive_range(count):
    assert Rules(question_count=count, pass_score=0.8).question_count == count


@pytest.mark.parametrize("count", [0, 21, -1, True, "3", 2.5])
def test_question_count_rejects_out_of_contract_input(count):
    with pytest.raises(ValidationError):
        Rules(question_count=count, pass_score=0.8)


@pytest.mark.parametrize("threshold", [0, 0.8, 1])
def test_pass_score_accepts_inclusive_range(threshold):
    assert Rules(question_count=3, pass_score=threshold).pass_score == threshold

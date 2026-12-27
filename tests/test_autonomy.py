"""Tests for the shared autonomy scale added to the core types."""

import pytest

from crusaders import (
    HUMAN_CONTROLLED_LEVELS,
    HUMAN_IN_THE_LOOP_LEVELS,
    AutonomyLevel,
    Role,
    SessionState,
    level_for_role,
    role_for_level,
)

EXPECTED = [
    ("operator", 0),
    ("collaborator", 1),
    ("consultant", 2),
    ("approver", 3),
    ("observer", 4),
    ("machine-only", 5),
]


def test_six_levels_with_scores():
    assert [(level.value, level.score) for level in AutonomyLevel] == EXPECTED
    assert len(AutonomyLevel) == 6


@pytest.mark.parametrize(("value", "score"), EXPECTED)
def test_members_are_string_enums(value, score):
    level = AutonomyLevel(value)
    assert isinstance(level, str)
    assert level.score == score


def test_human_controlled_levels():
    assert HUMAN_CONTROLLED_LEVELS == {
        AutonomyLevel.OPERATOR,
        AutonomyLevel.COLLABORATOR,
        AutonomyLevel.CONSULTANT,
    }


def test_human_in_the_loop_levels():
    assert HUMAN_IN_THE_LOOP_LEVELS == {
        AutonomyLevel.APPROVER,
        AutonomyLevel.OBSERVER,
    }
    assert HUMAN_CONTROLLED_LEVELS.isdisjoint(HUMAN_IN_THE_LOOP_LEVELS)
    assert HUMAN_CONTROLLED_LEVELS | HUMAN_IN_THE_LOOP_LEVELS | {AutonomyLevel.MACHINE_ONLY} == set(
        AutonomyLevel
    )


@pytest.mark.parametrize(
    ("level", "role"),
    [
        (AutonomyLevel.OPERATOR, Role.EXPERT),
        (AutonomyLevel.COLLABORATOR, Role.EXPERT),
        (AutonomyLevel.CONSULTANT, Role.EXPERT),
        (AutonomyLevel.APPROVER, Role.AI),
        (AutonomyLevel.OBSERVER, Role.AI),
        (AutonomyLevel.MACHINE_ONLY, Role.AI),
    ],
)
def test_role_for_level(level, role):
    assert role_for_level(level) is role
    assert role_for_level(level.value) is role


@pytest.mark.parametrize(
    ("role", "level"),
    [(Role.EXPERT, AutonomyLevel.COLLABORATOR), (Role.AI, AutonomyLevel.OBSERVER)],
)
def test_level_for_role(role, level):
    assert level_for_role(role) is level


def test_role_mapping_is_not_an_inverse():
    assert role_for_level(AutonomyLevel.OPERATOR) is Role.EXPERT
    assert level_for_role(Role.EXPERT) is AutonomyLevel.COLLABORATOR
    assert role_for_level(AutonomyLevel.MACHINE_ONLY) is Role.AI
    assert level_for_role(Role.AI) is AutonomyLevel.OBSERVER


def test_invalid_level_raises():
    with pytest.raises(ValueError):
        role_for_level("autopilot")
    with pytest.raises(ValueError):
        AutonomyLevel("autopilot")


def test_invalid_role_raises():
    with pytest.raises(ValueError):
        level_for_role("expert")  # type: ignore[arg-type]


def test_session_defaults_to_no_level():
    assert SessionState().autonomy_level is None
    session = SessionState(autonomy_level=AutonomyLevel.CONSULTANT)
    assert session.autonomy_level is AutonomyLevel.CONSULTANT

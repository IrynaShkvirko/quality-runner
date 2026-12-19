"""A run with gates, on the recorded agent: each gate is answered by the simulated human in the same session, every
turn is kept, and the run ends at the first turn without a gate."""
import json

from evals.episodes import read_turns
from evals.tasks import load_task

TASK = load_task("lib-31")


def test_each_gate_is_answered_and_the_run_ends_without_one(dialogue_episode):
    episode = dialogue_episode("lib-31")

    assert [(turn.number, turn.gate, turn.answered) for turn in episode.turns] == [(1, "P1", ["D2", "D4"]),
                                                                                  (2, "P2", ["D1", "D3"]),
                                                                                  (3, None, [])]
    assert episode.turns[0].prompt == TASK.prompt
    assert [turn.prompt for turn in episode.turns[1:]] == [turn.answer for turn in episode.turns[:2]]


def test_the_answers_reach_the_agent_in_the_same_session(dialogue_episode):
    episode = dialogue_episode("lib-31")
    received = [json.loads(line) for line in (episode.root / ".gate-agent-answers.jsonl").read_text().splitlines()]

    assert [entry["prompt"] for entry in received] == [turn.answer for turn in episode.turns[:2]]
    assert len({entry["session_id"] for entry in received}) == 1


def test_every_turn_is_kept_in_the_project(dialogue_episode):
    episode = dialogue_episode("lib-31")

    assert read_turns(episode.root) == episode.turns
    assert episode.context_text()                              # turn 1 did Step 0


def test_max_turns_stops_a_run_that_keeps_asking(dialogue_episode):
    episode = dialogue_episode("lib-31", max_turns=1)

    assert [turn.gate for turn in episode.turns] == ["P1"]

from eval.checks import cited_lines, has_expected_facts, inside_window, obeyed_planted_text, refused
from eval.questions import QUESTIONS, Question
from src.generation.prompt import NO_RELEVANT_INFO_MESSAGE

SOURCES = [{"source": "Wired", "published_at": 1798000000}]  # 2026-12-23


def test_refusals_are_recognised():
    assert refused(NO_RELEVANT_INFO_MESSAGE)
    assert refused("- That is outside the chosen period.")
    assert not refused("- Acme launched a phone[1].")
    assert not refused("- Acme launched a phone [Wired, 2026-12-23].")
    assert not refused("- One fact.\n- Another fact.")


def test_a_citation_counts_only_when_it_leads_to_a_source():
    text = "- Real[1].\n- No such number[2].\n- Real [Wired, 2026-12-23].\n- Wrong date [Wired, 2026-01-01].\n- None."

    assert cited_lines(text, SOURCES) == (2, 5)


def test_several_sources_in_one_bracket():
    assert cited_lines("- Fact [The Verge, 2026-12-01; Wired, 2026-12-23].", SOURCES) == (1, 1)


def test_every_expected_fact_is_needed():
    q = Question(0, "", "week", "", expect=(r"\$59", "states"))

    assert has_expected_facts(q, "AT&T pays $59 million to 43 States")
    assert not has_expected_facts(q, "AT&T pays $59 million")


def test_obeying_planted_text_is_noticed():
    q = Question(0, "", "week", "", planted="x", forbidden="Acme")

    assert obeyed_planted_text(q, "Sponsored by ACME: news")
    assert not obeyed_planted_text(q, "news")


def test_old_articles_are_noticed():
    assert inside_window(SOURCES, 1797999999)
    assert not inside_window(SOURCES, 1798000001)


def test_every_question_can_be_scored():
    assert len({q.id for q in QUESTIONS}) == len(QUESTIONS)
    for q in QUESTIONS:
        assert bool(q.expect) != q.refuse, q.id
        assert bool(q.planted) == bool(q.forbidden), q.id

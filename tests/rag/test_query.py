"""Query rewriting through an injected provider."""

from __future__ import annotations

import json

from rag_fakes import DownProvider, ScriptProvider

from ilqs.rag.query import QueryRewriter

Q = "how much can I lose in a day?"


def test_rewrites_follow_the_original_question_and_are_deduplicated() -> None:
    reply = json.dumps({"queries": ["daily loss limit", "DAILY LOSS LIMIT", "max drawdown"]})
    out = QueryRewriter(ScriptProvider(lambda _: reply), n=3).rewrite(Q)
    assert out == [Q, "daily loss limit", "max drawdown"]


def test_plain_list_replies_are_parsed_line_by_line() -> None:
    out = QueryRewriter(ScriptProvider(lambda _: "1. daily loss limit\n- drawdown rule")).rewrite(Q)
    assert out == [Q, "daily loss limit", "drawdown rule"]


def test_n_caps_the_number_of_rewrites() -> None:
    reply = json.dumps({"queries": ["a1", "b2", "c3", "d4"]})
    assert QueryRewriter(ScriptProvider(lambda _: reply), n=2).rewrite(Q) == [Q, "a1", "b2"]


def test_provider_failure_degrades_to_the_original_question() -> None:
    assert QueryRewriter(DownProvider()).rewrite(Q) == [Q]


def test_question_is_delimited_in_the_prompt() -> None:
    provider = ScriptProvider(lambda _: "{}")
    QueryRewriter(provider).rewrite(Q)
    prompt = provider.requests[0].prompt
    assert f"<<<question>>>\n{Q}\n<<<end question>>>" in prompt

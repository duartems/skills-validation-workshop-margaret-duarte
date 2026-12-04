"""Unit tests and Golden QA benchmark for ADS Policy RAG Corpus and Search Tool."""

import json
from pathlib import Path
from app.rag.corpus import PolicyCorpusManager
from app.rag.search_tool import ads_policy_search_tool
from app.subagents.policy_rag import policy_rag_agent

GOLDEN_QA_PATH = Path(__file__).parent.parent.parent / "eval" / "_replaced_backup" / "golden_rag_qa.json"


def test_corpus_loading():
    """Verify that all 5 SOP markdown documents are parsed into section chunks."""
    corpus = PolicyCorpusManager()
    assert corpus.total_docs > 10  # 5 docs split into ~15-20 section chunks
    doc_ids = {c.doc_id for c in corpus.chunks}
    assert "ADS-SOP-OPS-101" in doc_ids
    assert "ADS-SOP-OPS-201" in doc_ids
    assert "ADS-SOP-ENV-301" in doc_ids
    assert "ADS-SOP-SAF-401" in doc_ids
    assert "ADS-SOP-VEH-501" in doc_ids


def test_golden_qa_benchmark():
    """Benchmark the search tool against the 10 Golden Q&A evaluation cases."""
    with open(GOLDEN_QA_PATH, "r") as f:
        qa_cases = json.load(f)

    for case in qa_cases:
        query = case["question"]
        expected_citation = case["expected_citation"]
        res = ads_policy_search_tool(query)

        if expected_citation == "UNRESOLVED":
            assert res["status"] == "UNRESOLVED", f"Expected UNRESOLVED for query: {query}"
            assert res["escalation_required"] is True
        else:
            assert res["status"] == "RESOLVED", f"Failed retrieval for query: {query}"
            # Check citation match
            assert res["primary_citation"] == expected_citation, (
                f"Citation mismatch for '{query}': Got {res['primary_citation']}, expected {expected_citation}"
            )
            # Check expected keywords in text
            primary_text = res["matches"][0]["text"].lower()
            for kw in case["expected_keywords"]:
                assert kw.lower() in primary_text, f"Keyword '{kw}' missing from retrieved chunk for query '{query}'"


def test_anti_hallucination_on_nonsense():
    """Verify that irrelevant or non-existent queries strictly return UNRESOLVED."""
    nonsense_queries = [
        "What are the rules for commercial drone deliveries in Thompson Pass?",
        "Submarine maintenance procedures in Prince William Sound",
        "Quantum computing data center cooling protocols",
    ]
    for q in nonsense_queries:
        res = ads_policy_search_tool(q)
        assert res["status"] == "UNRESOLVED", f"Expected UNRESOLVED for nonsense query: {q}"
        assert res["escalation_required"] is True


def test_policy_rag_agent_definition():
    """Verify policy_rag_agent configuration, description, and tool attachment."""
    assert policy_rag_agent.name == "ads_policy_rag_agent"
    assert policy_rag_agent.description is not None and len(policy_rag_agent.description.strip()) > 0
    assert len(policy_rag_agent.tools) == 1
    assert policy_rag_agent.tools[0] == ads_policy_search_tool
    assert policy_rag_agent.output_key is None

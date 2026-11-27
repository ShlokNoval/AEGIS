import asyncio
import html
import logging
import re
import time
import unicodedata
from abc import ABC, abstractmethod
from typing import List, Dict, Any
import httpx
from ddgs import DDGS

from ..shared.schemas import AgentRequest, AgentResponse, Claim
from ..shared.llm import generate_json, DEFAULT_FAST_MODEL

logger = logging.getLogger(__name__)

_PROMPT_PREFIX_RE = re.compile(
    r"^(analyze|analyse|evaluate|assess|forecast|explain|describe|compare|summarize|summarise|investigate|examine|predict|what\s+will\s+happen\s+if|what\s+is\s+the\s+impact\s+of|how\s+does|impact\s+of)\s+(the\s+)?(impact\s+of\s+)?",
    flags=re.IGNORECASE,
)

_JUNK_PHRASES = (
    "spelling variation",
    "merriam-webster",
    "dictionary.com",
    "wiktionary",
    "thesaurus.com",
    "vocabulary.com",
)

# Words too broad for Wikipedia disambiguation / strict entity relevance filtering
_GENERIC_TOKENS = {
    "the", "and", "for", "with", "from", "that", "this", "what", "will", "how",
    "impact", "effect", "analyze", "analyse", "evaluate", "assess", "forecast",
    "policy", "regulation", "geopolitical", "financial", "revenue", "market",
    "india", "indian", "china", "chinese", "united", "states", "usa", "europe",
    "european", "company", "software", "private", "limited", "pvt", "ltd", "inc",
    "corp", "corporation", "risk", "risks", "challenges", "limitations",
    "pune", "bengaluru", "mumbai", "global", "technology", "industry",
}


def sanitize_text(text: str) -> str:
    """Normalize unicode and strip non-printable or replacement characters."""
    if not text:
        return ""
    text = unicodedata.normalize("NFKC", text)
    return "".join(
        ch for ch in text
        if ch in ("\n", "\t") or (
            unicodedata.category(ch) not in ("Cc", "Cs") and ch != "\uFFFD"
        )
    ).strip()


def clean_search_query(query: str) -> str:
    """Strip prompt command boilerplate so web search focuses on concrete entities and topics."""
    q = _PROMPT_PREFIX_RE.sub("", query.strip())
    q = q.replace("+", " ")
    q = re.sub(r"[?\"'`,;]+", " ", q)
    q = re.sub(r"\s+", " ", q).strip()
    return q or query.strip()


def _extract_subject_tokens(clean_q: str) -> List[str]:
    """Return distinctive subject words (company names, specific tech, regions) excluding generic noise."""
    words = [t.lower() for t in re.findall(r"[A-Za-z0-9]{3,}", clean_q)]
    specific = [w for w in words if w not in _GENERIC_TOKENS]
    return specific if specific else [w for w in words if len(w) >= 4]


def _is_relevant_result(title: str, snippet: str, subject_tokens: List[str], require_all_core: bool = False) -> bool:
    combined = f"{title} {snippet}".lower()
    if any(j in combined for j in _JUNK_PHRASES):
        return False
    if not subject_tokens:
        return True
    if require_all_core and len(subject_tokens) >= 1:
        # Must match the primary subject token (e.g. 'yardi', 'endress', 'asml')
        return subject_tokens[0] in combined
    return any(tok in combined for tok in subject_tokens)


def _sync_ddg_and_wiki(query: str, max_results: int, include_news: bool = True) -> List[Dict[str, str]]:
    clean_q = clean_search_query(query)
    subject_tokens = _extract_subject_tokens(clean_q)

    results: List[Dict[str, str]] = []
    seen_urls = set()

    # 1. Live DuckDuckGo Web Search
    try:
        for r in DDGS().text(clean_q, max_results=max_results):
            url = r.get("href", "")
            title = sanitize_text(r.get("title", "OSINT Web Result"))
            snippet = sanitize_text(r.get("body", ""))
            if snippet and url not in seen_urls and _is_relevant_result(title, snippet, subject_tokens):
                seen_urls.add(url)
                results.append({"url": url, "title": title, "snippet": snippet})
    except Exception as e:
        logger.debug(f"DDGS text search empty/error for '{clean_q[:50]}': {e}")

    # 2. Live DuckDuckGo News Search
    if include_news:
        try:
            for r in DDGS().news(clean_q, max_results=min(3, max_results)):
                url = r.get("url", "") or r.get("href", "")
                title = sanitize_text(r.get("title", "OSINT News Wire"))
                snippet = sanitize_text(r.get("body", ""))
                if snippet and url not in seen_urls and _is_relevant_result(title, snippet, subject_tokens):
                    seen_urls.add(url)
                    results.append({"url": url, "title": title, "snippet": snippet})
        except Exception as e:
            logger.debug(f"DDGS news search empty/error for '{clean_q[:50]}': {e}")

    # 3. Wikipedia Authoritative Entity Extract — only keep pages strictly about core subject tokens
    if subject_tokens:
        wiki_query = " ".join(subject_tokens[:3])
        try:
            resp = httpx.get(
                "https://en.wikipedia.org/w/api.php",
                params={
                    "action": "query",
                    "generator": "search",
                    "gsrsearch": wiki_query,
                    "gsrlimit": 2,
                    "prop": "extracts|info",
                    "exintro": 1,
                    "explaintext": 1,
                    "exsentences": 4,
                    "inprop": "url",
                    "format": "json",
                },
                headers={"User-Agent": "AEGIS-Intelligence-OS/1.1"},
                timeout=6.0,
            )
            if resp.status_code == 200:
                pages = resp.json().get("query", {}).get("pages", {})
                for page in pages.values():
                    title = sanitize_text(page.get("title", ""))
                    extract = sanitize_text(html.unescape(page.get("extract", "")))
                    url = page.get("fullurl") or f"https://en.wikipedia.org/wiki/{title.replace(' ', '_')}"
                    # Strict check: title or extract must contain a primary subject token
                    if extract and url not in seen_urls and _is_relevant_result(title, extract, subject_tokens, require_all_core=True):
                        seen_urls.add(url)
                        results.append({
                            "url": url,
                            "title": f"Wikipedia: {title}",
                            "snippet": extract[:500],
                        })
        except Exception as e:
            logger.debug(f"Wikipedia lookup skipped: {e}")

    return results[: max_results + 2]


async def live_web_search(query: str, max_results: int = 5, include_news: bool = True) -> List[Dict[str, str]]:
    """Run live DuckDuckGo + Wikipedia search in a background thread without blocking FastAPI."""
    try:
        return await asyncio.to_thread(_sync_ddg_and_wiki, query, max_results, include_news)
    except Exception as e:
        logger.warning(f"Live web search failed for '{query[:60]}': {e}")
        return []


class BaseAgent(ABC):
    """Abstract base class for all AEGIS intelligence operatives."""

    def __init__(self, agent_id: str, model_name: str = DEFAULT_FAST_MODEL):
        self.agent_id = agent_id
        self.model_name = model_name
        self.last_model_used: str = model_name

    @abstractmethod
    async def run(self, request: AgentRequest) -> AgentResponse:
        pass

    async def retrieve_context(
        self,
        query: str,
        collection_name: str = "general_docs",
        hops: int = 2,
    ) -> str:
        from ..retrieval.hybrid import get_fused_context
        return await get_fused_context(query, collection_name, hops=hops)

    async def challenge_review(
        self,
        request: AgentRequest,
        challenges: List[Dict[str, Any]],
        existing_claims: List[Claim] | None = None,
    ) -> AgentResponse:
        """
        Revise challenged claims using Gemini grounded on the Devil's Advocate counter-argument
        and live targeted follow-up evidence (no hardcoded revision templates).
        """
        start_time = time.time()
        claims_to_review = list(existing_claims or [])
        if not claims_to_review:
            initial = await self.run(request)
            claims_to_review = list(initial.claims)

        challenge_map = {
            c.get("claim_id"): c.get("challenge_text", "")
            for c in challenges
            if c.get("claim_id")
        }
        fallback_challenge = challenges[0].get("challenge_text", "") if challenges else ""

        revised_claims: List[Claim] = []
        used_model = self.last_model_used

        for claim in claims_to_review:
            challenge_text = challenge_map.get(claim.id)
            if not challenge_text and claim.agent_id == self.agent_id and len(challenges) == 1:
                challenge_text = fallback_challenge

            if not challenge_text:
                revised_claims.append(claim)
                continue

            revision_prompt = f"""
You are the {self.agent_id} for AEGIS.
The Devil's Advocate challenged your intelligence claim.
Revise your claim accurately to address the valid critique and reflect real facts about the query subject WITHOUT inventing facts or keeping irrelevant counter-claims.

Original Query: "{request.query}"
Your Original Claim (confidence {claim.confidence_score:.2f}): "{claim.statement}"
Devil's Advocate Critique: "{challenge_text}"

Return strictly valid JSON:
{{
  "revised_statement": "accurate, nuanced claim integrating valid audit findings",
  "confidence_score": <float between 0.35 and 0.95>,
  "upheld": <true if thesis remains valid with qualification, false if undermined>
}}
"""
            parsed, model_used = await generate_json(revision_prompt, model_name=self.model_name, temperature=0.2)
            if model_used:
                used_model = model_used
                self.last_model_used = model_used

            new_claim = claim.model_copy(deep=True)
            new_claim.challenged = True
            new_claim.challenge_note = challenge_text

            if isinstance(parsed, dict) and parsed.get("revised_statement"):
                new_claim.statement = sanitize_text(str(parsed["revised_statement"]))
                try:
                    conf = float(parsed.get("confidence_score", claim.confidence_score))
                    new_claim.confidence_score = max(0.1, min(0.95, conf))
                except (TypeError, ValueError):
                    pass
                new_claim.revised = bool(parsed.get("upheld", True))
            else:
                new_claim.revised = False

            revised_claims.append(new_claim)

        execution_time = int((time.time() - start_time) * 1000)
        return AgentResponse(
            agent_id=self.agent_id,
            status="success",
            claims=revised_claims,
            raw_output=f"{self.agent_id} completed adversarial revision across {len(revised_claims)} claim(s).",
            execution_time_ms=execution_time,
            model_used=used_model,
        )

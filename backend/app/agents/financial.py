import asyncio
import time
import json
import logging
from typing import List, Dict, Any, Tuple
import yfinance as yf

from .base import BaseAgent, clean_search_query, live_web_search, sanitize_text
from ..shared.schemas import AgentRequest, AgentResponse, Claim, SourceCitation
from ..shared.constants import SourceTier
from ..shared.llm import generate_json, DEFAULT_FAST_MODEL
from ..retrieval.graph import extract_entities

logger = logging.getLogger(__name__)

# Generic acronyms that must NEVER trigger false ticker lookup (e.g. 'AI' -> C3.ai)
STOP_TICKER_TERMS = {
    "ai", "ml", "it", "us", "uk", "eu", "un", "ev", "api", "llm", "rag",
    "os", "gpu", "cpu", "duv", "euv", "ip", "ceo", "cfo", "cto", "gdp",
    "cpi", "iot", "b2b", "b2c", "saas", "eda", "hbm", "r&d", "arfi",
}

# Fast-path domain keyword → liquid ticker mapping; supplemented dynamically via yfinance.Search
KEYWORD_TICKER_MAP = {
    "asml": ("ASML", "ASML Holding NV"),
    "lithography": ("ASML", "ASML Holding NV"),
    "duv": ("ASML", "ASML Holding NV"),
    "tsmc": ("TSM", "Taiwan Semiconductor Manufacturing Co"),
    "foundry": ("TSM", "Taiwan Semiconductor Manufacturing Co"),
    "nvidia": ("NVDA", "NVIDIA Corporation"),
    "h20": ("NVDA", "NVIDIA Corporation"),
    "chip": ("SMH", "VanEck Semiconductor ETF"),
    "semiconductor": ("SMH", "VanEck Semiconductor ETF"),
    "oil": ("CL=F", "Crude Oil Futures (WTI)"),
    "petroleum": ("CL=F", "Crude Oil Futures (WTI)"),
    "energy": ("XLE", "Energy Select Sector SPDR"),
    "gas": ("NG=F", "Natural Gas Futures"),
    "gold": ("GC=F", "Gold Futures"),
    "defense": ("ITA", "iShares U.S. Aerospace & Defense ETF"),
    "radar": ("LMT", "Lockheed Martin Corp"),
    "lockheed": ("LMT", "Lockheed Martin Corp"),
    "rtx": ("RTX", "RTX Corporation"),
    "raytheon": ("RTX", "RTX Corporation"),
    "cloud": ("QQQ", "Invesco QQQ Trust"),
    "microsoft": ("MSFT", "Microsoft Corp"),
    "google": ("GOOGL", "Alphabet Inc"),
    "alphabet": ("GOOGL", "Alphabet Inc"),
    "apple": ("AAPL", "Apple Inc"),
    "amazon": ("AMZN", "Amazon.com Inc"),
    "meta": ("META", "Meta Platforms Inc"),
    "tesla": ("TSLA", "Tesla Inc"),
    "shipping": ("ZIM", "ZIM Integrated Shipping Services"),
    "maritime": ("ZIM", "ZIM Integrated Shipping Services"),
}


def _sync_yf_search_and_quote(query: str) -> List[Dict[str, Any]]:
    """Resolve relevant public equity tickers dynamically via yfinance and fetch live quotes."""
    q_lower = query.lower()
    assets: List[Tuple[str, str]] = []
    seen_syms = set()

    # 1. Domain keyword matches
    for kw, (sym, label) in KEYWORD_TICKER_MAP.items():
        if kw in q_lower and sym not in seen_syms:
            seen_syms.add(sym)
            assets.append((sym, label))

    # 2. Live Yahoo Finance symbol search for named non-acronym organizations in query
    for ent in extract_entities(query.replace("+", " ")):
        ent_name = ent["text"].strip()
        ent_lower = ent_name.lower()
        if len(ent_name) <= 2 or ent_lower in STOP_TICKER_TERMS:
            continue
        if ent["type"] in ("Organization", "Technology"):
            try:
                search_res = yf.Search(ent_name)
                ent_words = [w for w in ent_lower.split() if len(w) >= 3]
                for q in (search_res.quotes or [])[:3]:
                    sym = q.get("symbol")
                    name = str(q.get("shortname") or q.get("longname") or "")
                    name_lower = name.lower()
                    # Verify quote actually matches the requested organization name
                    if sym and sym not in seen_syms and any(w in name_lower for w in ent_words):
                        seen_syms.add(sym)
                        assets.append((sym, name or sym))
                        break
            except Exception as e:
                logger.debug(f"yf.Search failed for '{ent_name}': {e}")

    # 3. If no company-specific listed equity exists, include broad market benchmarks explicitly tagged
    is_benchmark = False
    if not assets:
        is_benchmark = True
        assets = [
            ("SPY", "S&P 500 ETF (Broad Market Benchmark)"),
            ("QQQ", "Invesco QQQ (Technology Sector Benchmark)"),
        ]

    quotes: List[Dict[str, Any]] = []
    for sym, display_name in assets[:3]:
        try:
            ticker = yf.Ticker(sym)
            info = ticker.info or {}
            price = (
                info.get("currentPrice")
                or info.get("regularMarketPrice")
                or info.get("previousClose")
            )
            currency = info.get("currency", "USD")
            change = info.get("regularMarketChangePercent")
            change_str = f" ({change:+.2f}%)" if change is not None else ""
            market_cap = info.get("marketCap")
            cap_str = f"${market_cap / 1e9:.1f}B" if market_cap else "Unavailable"

            if price is not None:
                quotes.append({
                    "symbol": sym,
                    "name": display_name,
                    "is_benchmark": is_benchmark,
                    "price": price,
                    "currency": currency,
                    "change_str": change_str,
                    "market_cap": cap_str,
                    "url": f"https://finance.yahoo.com/quote/{sym}",
                    "success": True,
                })
        except Exception as e:
            logger.debug(f"yfinance quote retrieval failed for {sym}: {e}")

    return quotes


class FinancialAgent(BaseAgent):
    """
    Financial Operative
    Monitors live equity indices, company valuations (yfinance), live financial news (DuckDuckGo),
    and financial intelligence dossiers via GraphRAG.
    """

    def __init__(self, agent_id: str = "financial_agent", model_name: str = DEFAULT_FAST_MODEL):
        super().__init__(agent_id, model_name)

    async def run(self, request: AgentRequest) -> AgentResponse:
        start_time = time.time()
        query = request.query

        clean_q = clean_search_query(query)
        market_quotes, fin_news, rag_context = await asyncio.gather(
            asyncio.to_thread(_sync_yf_search_and_quote, query),
            live_web_search(f"{clean_q} financial revenue", max_results=5),
            self.retrieve_context(query, collection_name="general_docs", hops=request.graph_hops),
        )

        llm_prompt = f"""
You are the Financial Intelligence Operative for AEGIS.
Analyze the financial, market valuation, supply-chain cost, and economic dimensions of the user's query using ONLY the Live Market Telemetry, Live Financial News, and Internal Dossiers below.
Generate 2 concise, high-signal analytical claims directly relevant to the user's query.

ANTI-HALLUCINATION RULES:
- Cite ONLY real numbers, tickers, quotes, or news facts visible in the inputs below.
- If the target organization in the query is privately held (not in market_quotes), clearly analyze financial exposure using the Live Financial News and only cite `market_quotes` as sector/macro context if labeled benchmark.
- Do NOT fabricate stock prices or percentages.

Query: "{query}"

Live Yahoo Finance Telemetry:
{json.dumps(market_quotes, indent=2)}

Live Financial & Business News (DuckDuckGo):
{json.dumps(fin_news, indent=2)}

Internal Dossier Context (GraphRAG):
{rag_context}

Return strictly valid JSON array:
[
  {{
    "statement": "precise analytical financial claim tied to the query",
    "confidence_score": 0.86,
    "source_title": "title of source (e.g., Yahoo Finance Telemetry or news title)",
    "source_url": "URL from quote or news lead",
    "source_tier": 1 or 2,
    "snippet": "verbatim supporting quote metrics or news excerpt"
  }}
]
"""
        parsed, used_model = await generate_json(llm_prompt, model_name=self.model_name, temperature=0.15)
        if used_model:
            self.last_model_used = used_model

        claims: List[Claim] = []
        if isinstance(parsed, list):
            for idx, item in enumerate(parsed[:3]):
                statement = sanitize_text(str(item.get("statement", "")))
                if not statement:
                    continue
                raw_tier = item.get("source_tier", 1)
                tier_enum = SourceTier.TIER_1 if int(raw_tier) == 1 else SourceTier.TIER_2
                source = SourceCitation(
                    id=f"src_fin_{idx}",
                    url=str(item.get("source_url") or (fin_news[idx]["url"] if idx < len(fin_news) else "") or ""),
                    title=sanitize_text(str(item.get("source_title") or "Live Financial Telemetry")),
                    tier=tier_enum,
                    trust_score=0.92 if tier_enum == SourceTier.TIER_1 else 0.84,
                    snippet=sanitize_text(str(item.get("snippet") or statement)),
                )
                try:
                    conf = max(0.1, min(0.98, float(item.get("confidence_score", 0.86))))
                except (TypeError, ValueError):
                    conf = 0.86
                claims.append(Claim(
                    id=f"clm_fin_{idx}",
                    statement=statement,
                    confidence_score=conf,
                    sources=[source],
                    agent_id=self.agent_id,
                    model_used=used_model or self.model_name,
                ))

        # Grounded fallback strictly from real retrieved financial news / live Yahoo quotes (no fake canned prose)
        if not claims:
            for idx, news in enumerate(fin_news[:1]):
                snippet = news.get("snippet", "").strip()
                if snippet:
                    source = SourceCitation(
                        id=f"src_fin_news_{idx}",
                        url=news.get("url", ""),
                        title=news.get("title", "Financial News Lead"),
                        tier=SourceTier.TIER_2,
                        trust_score=0.83,
                        snippet=snippet[:300],
                    )
                    claims.append(Claim(
                        id=f"clm_fin_news_{idx}",
                        statement=snippet[:240] + ("." if not snippet.endswith(".") else ""),
                        confidence_score=0.80,
                        sources=[source],
                        agent_id=self.agent_id,
                        model_used=used_model or self.model_name,
                    ))
            if market_quotes:
                q0 = market_quotes[0]
                price_disp = f"{q0['price']} {q0['currency']}{q0['change_str']}"
                source = SourceCitation(
                    id="src_fin_yf_0",
                    url=q0["url"],
                    title=f"Yahoo Finance Live Quote ({q0['symbol']})",
                    tier=SourceTier.TIER_1,
                    trust_score=0.93,
                    snippet=f"{q0['name']} ({q0['symbol']}): {price_disp}, Market Cap: {q0['market_cap']}",
                )
                claims.append(Claim(
                    id="clm_fin_yf_0",
                    statement=f"Live market data shows {q0['name']} ({q0['symbol']}) trading at {price_disp} (Market Cap: {q0['market_cap']}).",
                    confidence_score=0.88,
                    sources=[source],
                    agent_id=self.agent_id,
                    model_used=used_model or self.model_name,
                ))

        execution_time = int((time.time() - start_time) * 1000)
        return AgentResponse(
            agent_id=self.agent_id,
            status="success",
            claims=claims,
            raw_output=f"Financial analysis completed using {self.last_model_used} across {len(market_quotes)} live market quotes.",
            execution_time_ms=execution_time,
            model_used=self.last_model_used,
        )

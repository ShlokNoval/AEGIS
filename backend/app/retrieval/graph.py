import json
import logging
from typing import List, Dict, Any, Optional
import spacy
from ..shared.neo4j_client import neo4j_client
from ..shared.llm import generate_json, DEFAULT_REASONING_MODEL
from ..database import local_db

logger = logging.getLogger(__name__)

try:
    nlp = spacy.load("en_core_web_sm")
except OSError:
    logger.warning("Spacy model 'en_core_web_sm' not found. Downloading...")
    import spacy.cli
    spacy.cli.download("en_core_web_sm")
    nlp = spacy.load("en_core_web_sm")


def extract_entities(text: str) -> List[Dict[str, str]]:
    """Extract organizations, people, and geopolitical entities using spaCy NER."""
    doc = nlp(text)
    entities: List[Dict[str, str]] = []
    seen = set()

    label_map = {
        "ORG": "Organization",
        "PERSON": "Person",
        "GPE": "Country",
        "NORP": "Government",
        "LAW": "Policy",
        "PRODUCT": "Technology",
    }

    for ent in doc.ents:
        if ent.label_ in label_map:
            cleaned = ent.text.strip()
            if len(cleaned) < 2 or cleaned.lower() in seen:
                continue
            seen.add(cleaned.lower())
            entities.append({"text": cleaned, "type": label_map[ent.label_]})

    return entities


def retrieve_graph_context(query: str, hops: int = 2) -> List[str]:
    """Retrieve relational context from Neo4j (if live) and persistent SQLite Knowledge Graph."""
    entities = extract_entities(query)
    context_strings: List[str] = []

    if neo4j_client.is_connected() and entities:
        for entity in entities:
            cypher_match = f"""
            MATCH (n:{entity['type']})
            WHERE toLower(n.name) CONTAINS toLower($name)
            RETURN n LIMIT 1
            """
            match_result = neo4j_client.query(cypher_match, {"name": entity["text"]})
            if not match_result:
                continue

            node_id = match_result[0]["n"].element_id
            if hops == 1:
                cypher_expand = """
                MATCH (n)-[r]-(m)
                WHERE elementId(n) = $node_id
                RETURN n.name as source, type(r) as relationship, m.name as target, labels(m)[0] as target_type
                LIMIT 10
                """
            else:
                cypher_expand = """
                MATCH (n)-[r]-(m)-[r2]-(p)
                WHERE elementId(n) = $node_id
                RETURN n.name as source, type(r) as rel1, m.name as intermediate, type(r2) as rel2, p.name as target
                LIMIT 10
                """

            expand_results = neo4j_client.query(cypher_expand, {"node_id": node_id})
            for res in expand_results:
                if hops == 1:
                    context_strings.append(
                        f"{res.get('source')} {res.get('relationship')} {res.get('target')} ({res.get('target_type')})"
                    )
                else:
                    context_strings.append(
                        f"{res.get('source')} {res.get('rel1')} {res.get('intermediate')} {res.get('rel2')} {res.get('target')}"
                    )

    graph_data = local_db.query_graph(query_text=query, limit=25)
    node_names = {n["id"]: n["name"] for n in graph_data.get("nodes", [])}
    for link in graph_data.get("links", []):
        src = node_names.get(link["source"], link["source"])
        tgt = node_names.get(link["target"], link["target"])
        context_strings.append(f"{src} {link['label']} {tgt}")

    return list(dict.fromkeys(context_strings))


async def extract_and_persist_query_graph(
    query_text: str,
    claims: List[Any],
    query_id: str,
    briefing: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """
    Build a structured, causal Knowledge Graph showing the real interconnections between
    the target entity, technological/geopolitical drivers, risks, market impacts, and actions.
    """
    claim_texts = [
        getattr(c, "statement", "") if not isinstance(c, dict) else c.get("statement", "")
        for c in claims
    ]
    claim_texts = [t for t in claim_texts if t]

    briefing_context = {}
    if isinstance(briefing, dict):
        briefing_context = {
            "summary": briefing.get("executive_summary", ""),
            "risks": briefing.get("risk_assessment", []),
            "market": briefing.get("market_impact", {}),
            "actions": briefing.get("recommendations", []),
        }

    nodes: List[Dict[str, Any]] = []
    links: List[Dict[str, Any]] = []

    llm_prompt = f"""
You are the Knowledge Graph Architect for AEGIS.
Construct a crystal-clear, executive-readable Entity & Causal Interconnection Graph for the user's analysis.
The graph MUST visually explain how different aspects of this situation affect each other:
  - Target Organization / Core Actor (`Organization` or `Target`)
  - Primary Catalyst / Technology (`Technology`)
  - Market & Financial Impacts (`Market`)
  - Operational / Regulatory Risks (`Risk` or `Policy`)
  - Key Location / Jurisdiction (`Country` or `Government`)
  - Recommended Mitigation / Future Action (`Action`)

STRICT RULES:
- Include 7 to 11 concrete, query-specific nodes (never generic fluff, never irrelevant random names).
- Every node `name` must be concise (under 28 characters) so it displays cleanly on screen.
- Every node MUST include a 1-sentence `description` explaining why it matters in this analysis.
- Connect the nodes with 8 to 14 clear directional `links` using meaningful uppercase action verbs like `DISRUPTS`, `IMPACTS_MARGIN`, `EXPOSES_TO`, `REGULATED_BY`, `OPERATES_IN`, `DRIVES_EFFICIENCY`, `MITIGATED_BY`, `REQUIRES` (NEVER use `CO_OCCURS_WITH`).

Query: "{query_text}"

Verified Claims:
{json.dumps(claim_texts, indent=2)}

Briefing Context:
{json.dumps(briefing_context, indent=2)}

Return strictly valid JSON:
{{
  "nodes": [
    {{
      "id": "SHORT_UPPER_ID",
      "name": "Concise Readable Name",
      "type": "Organization" | "Technology" | "Market" | "Risk" | "Policy" | "Action" | "Country" | "Government",
      "country": "Country or Global",
      "tier": "Short Role Tag",
      "description": "1-sentence explanation of this node's role and impact."
    }}
  ],
  "links": [
    {{
      "source": "SOURCE_ID",
      "target": "TARGET_ID",
      "label": "MEANINGFUL_VERB"
    }}
  ]
}}
"""
    parsed, used_model = await generate_json(
        llm_prompt,
        model_name=DEFAULT_REASONING_MODEL,
        temperature=0.15,
        max_output_tokens=3072,
    )
    if isinstance(parsed, dict) and parsed.get("nodes"):
        nodes = parsed.get("nodes", [])
        links = parsed.get("links", [])
        logger.info(f"Knowledge Graph extracted via {used_model}: {len(nodes)} nodes, {len(links)} edges")
    else:
        # Clean structural fallback if all LLM pools fail — keep entity nodes cleanly connected without noisy cities
        combined = f"{query_text}. " + " ".join(claim_texts)
        ents = [e for e in extract_entities(combined) if e["type"] in ("Organization", "Technology", "Policy", "Country")]
        hub_id = local_db._normalize_node_id(ents[0]["text"]) if ents else "SUBJECT_TARGET"
        for ent in ents[:8]:
            nid = local_db._normalize_node_id(ent["text"])
            nodes.append({
                "id": nid,
                "name": ent["text"][:32],
                "type": ent["type"],
                "country": ent["text"] if ent["type"] == "Country" else "Global",
                "tier": ent["type"],
                "description": f"Key {ent['type'].lower()} identified in intelligence analysis.",
            })
            if nid != hub_id:
                links.append({"source": hub_id, "target": nid, "label": "IMPACTS"})

    if nodes:
        local_db.save_graph_data(nodes=nodes, edges=links, query_id=query_id, source_doc=query_id)

        if neo4j_client.is_connected():
            id_to_node = {n.get("id", ""): n for n in nodes if n.get("id")}
            for n in nodes:
                label = "".join(ch for ch in (n.get("type") or "Entity") if ch.isalnum()) or "Entity"
                neo4j_client.execute_write(
                    f"MERGE (e:{label} {{name: $name}}) SET e.query_id = $qid, e.tier = $tier, e.description = $desc",
                    {
                        "name": n.get("name", n.get("id")),
                        "qid": query_id,
                        "tier": n.get("tier", ""),
                        "desc": n.get("description", ""),
                    },
                )
            for l in links:
                src = id_to_node.get(l.get("source", ""), {}).get("name") or l.get("source")
                tgt = id_to_node.get(l.get("target", ""), {}).get("name") or l.get("target")
                rel = "".join(ch if ch.isalnum() or ch == "_" else "_" for ch in l.get("label", "RELATED_TO")).upper()
                if src and tgt and rel:
                    neo4j_client.execute_write(
                        f"MATCH (a {{name: $src}}), (b {{name: $tgt}}) MERGE (a)-[:{rel}]->(b)",
                        {"src": src, "tgt": tgt},
                    )

    return {"nodes": nodes, "links": links}

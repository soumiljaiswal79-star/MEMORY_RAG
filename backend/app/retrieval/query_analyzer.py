"""Query analysis, entity identification, temporal intent detection, and expansion."""

import re
from dataclasses import dataclass, field


_EXPANSIONS = {
    "cctv": ["YOLOv8", "OpenCV", "video analytics", "surveillance", "camera"],
    "surveillance": ["CCTV", "YOLOv8", "OpenCV", "video"],
    "camera": ["CCTV", "OpenCV", "RTSP", "detection"],
    "cp": ["competitive programming", "Java", "C++", "algorithms"],
    "competitive programming": ["Java", "C++", "algorithms", "DSA"],
    "java": ["competitive programming", "programming language"],
    "c++": ["cpp", "competitive programming", "programming language"],
    "cpp": ["c++", "competitive programming"],
    "deploy": ["deployment", "Docker Compose", "Kubernetes", "hosting"],
    "deployment": ["Docker Compose", "Kubernetes", "container"],
    "db": ["database", "PostgreSQL", "Qdrant", "Neo4j"],
    "database": ["PostgreSQL", "SQL", "Qdrant", "Neo4j"],
    "project": ["building", "architecture", "stack"],
}

_KNOWN_ENTITIES = [
    "YOLOv8", "OpenCV", "CCTV", "FastAPI", "React", "TypeScript", "Python", "Java", "C++",
    "PostgreSQL", "Qdrant", "Neo4j", "Docker Compose", "Docker", "Kubernetes", "LlamaIndex",
    "Gemini", "OpenAI", "PyTorch", "Redis", "RTSP", "Tailwind CSS", "competitive programming",
]


@dataclass
class QueryAnalysis:
    original_query: str
    normalized_query: str
    entities: list[str] = field(default_factory=list)
    concepts: list[str] = field(default_factory=list)
    expanded_queries: list[str] = field(default_factory=list)
    temporal_intent: bool = False
    continuation_intent: bool = False


def analyze_query(query: str) -> QueryAnalysis:
    cleaned = query.strip()
    lower = cleaned.lower()

    entities: list[str] = []
    for ent in _KNOWN_ENTITIES:
        if ent.lower() in lower:
            entities.append(ent)

    # Also detect capitalized terms that aren't sentence starters
    for word in re.findall(r"\b[A-Z][A-Za-z0-9\+\#]{2,}\b", cleaned):
        if word not in entities and word not in {"Let", "Lets", "What", "How", "When", "Where", "Why", "Which", "Tell", "Show", "Can", "Did", "Does", "Have", "Remember"}:
            entities.append(word)

    temporal_intent = any(
        k in lower
        for k in ["before", "previously", "used to", "changed", "switched", "history", "timeline", "earlier", "last month", "january", "march", "updated", "old", "now"]
    )
    continuation_intent = any(
        k in lower for k in ["continue", "resume", "pick up", "back to", "where were we", "keep working", "next step"]
    )

    concepts: list[str] = []
    extra_terms: list[str] = []
    for trigger, syns in _EXPANSIONS.items():
        if trigger in lower:
            concepts.append(trigger)
            for s in syns:
                if s.lower() not in lower and s not in extra_terms:
                    extra_terms.append(s)

    expanded = [cleaned]
    if extra_terms:
        expanded.append(f"{cleaned} {' '.join(extra_terms[:5])}")
    if entities and len(entities) >= 1:
        expanded.append(" ".join(entities + concepts[:3]))

    # Deduplicate preserving order
    deduped: list[str] = []
    for q in expanded:
        q_norm = q.strip()
        if q_norm and q_norm not in deduped:
            deduped.append(q_norm)

    return QueryAnalysis(
        original_query=cleaned,
        normalized_query=" ".join(re.findall(r"[a-zA-Z0-9\+\#]+", lower)),
        entities=entities,
        concepts=concepts,
        expanded_queries=deduped[:3],
        temporal_intent=temporal_intent,
        continuation_intent=continuation_intent,
    )

import json
import re
from abc import ABC, abstractmethod
from collections.abc import Generator
from typing import Any

from app.core.config import get_settings
from app.core.logging import get_logger
from app.core.status import ComponentStatus, integration_registry
from app.schemas import ExtractedEntity, ExtractedMemoryCandidate

logger = get_logger(__name__)

_EXTRACTION_SYSTEM_PROMPT = """You are MemoryRAG's long-term memory extraction engine.
Extract ONLY durable, useful long-term facts worth remembering across conversations.
Ignore greetings, casual filler, temporary chatter, and questions without facts.
Return STRICT JSON matching:
{
  "memories": [
    {
      "content": "Concise standalone third-person or first-person memory statement",
      "category": "preference|fact|project|technical_decision|goal|learning_interest|event|relationship",
      "entities": ["Entity1", "Entity2"],
      "entity_details": [{"name": "Entity1", "entity_type": "person|project|technology|preference|event|organization|fact", "relation": "USES|WORKS_ON|PREFERS|DEPENDS_ON|RELATED_TO"}],
      "importance_score": 0.0-1.0,
      "confidence_score": 0.0-1.0,
      "statement_source": "user_direct",
      "status": "current|temporary",
      "topic_key": "short_normalized_topic_slug",
      "is_explicit_remember": false,
      "is_temporary": false
    }
  ]
}
If nothing is worth keeping, return {"memories": []}.
"""

_KNOWN_TECH = [
    "YOLOv8", "YOLOv9", "YOLO", "OpenCV", "PyTorch", "TensorFlow", "FastAPI", "Flask", "Django",
    "React", "Vite", "TypeScript", "JavaScript", "Tailwind CSS", "Tailwind", "Next.js", "Node.js",
    "Python", "Java", "C++", "Rust", "Go", "PostgreSQL", "Postgres", "MySQL", "SQLite", "MongoDB",
    "Qdrant", "Neo4j", "Redis", "Docker Compose", "Docker", "Kubernetes", "AWS", "GCP", "Azure",
    "LlamaIndex", "LangChain", "Sentence Transformers", "BGE", "Gemini", "OpenAI", "GraphQL",
    "REST", "JWT", "SQLAlchemy", "Alembic", "Pydantic", "Recharts", "React Flow", "Framer Motion",
    "Git", "Linux", "Windows", "Kafka", "Nginx", "RTSP", "ONNX", "TensorRT",
]

_FILLER_PATTERNS = [
    r"^(hi|hello|hey|yo|good morning|good evening|thanks|thank you|ok|okay|cool|great|nice|bye|sure|yes|no)[\s\!\.\?]*$",
]


def _extract_entities_heuristic(text: str) -> tuple[list[str], list[ExtractedEntity]]:
    entities: list[str] = []
    details: list[ExtractedEntity] = []
    seen: set[str] = set()
    lower = text.lower()

    for tech in _KNOWN_TECH:
        pattern = re.escape(tech.lower())
        if tech.lower() == "go":
            found = bool(re.search(r"\bgo(?:lang)?\b", lower)) and ("golang" in lower or "language" in lower or "use go" in lower)
        elif tech.lower() == "c++":
            found = "c++" in lower or bool(re.search(r"\bcpp\b", lower))
        elif tech.lower() == "rest":
            found = "rest api" in lower or "restful" in lower
        else:
            found = bool(re.search(rf"(?<![a-z0-9]){pattern}(?![a-z0-9])", lower))
        if found and tech.lower() not in seen:
            seen.add(tech.lower())
            entities.append(tech)
            details.append(ExtractedEntity(name=tech, entity_type="technology", relation="USES"))

    # Project phrases
    for m in re.finditer(r"(?:building|working on|developing|project called|my|the)\s+(?:a|an)?\s*([A-Za-z0-9][A-Za-z0-9\s\-]{2,34}?)\s+(?:project|app|system|pipeline|platform|dashboard|bot|engine|analytics)", text, re.IGNORECASE):
        proj = m.group(1).strip(" ,.")
        if proj and len(proj) >= 3 and proj.lower() not in seen and proj.lower() not in {"new", "this", "that", "next", "same"}:
            label = f"{proj} project" if "project" not in proj.lower() else proj
            seen.add(proj.lower())
            entities.append(label)
            details.append(ExtractedEntity(name=label, entity_type="project", relation="WORKS_ON"))

    # Organization phrases
    for m in re.finditer(r"\b(?:at|for|with|joined)\s+([A-Z][A-Za-z0-9&\-]{2,24}(?:\s+[A-Z][A-Za-z0-9&\-]{2,20})?)", text):
        org = m.group(1).strip()
        if org.lower() not in seen and org not in _KNOWN_TECH and org.lower() not in {"the", "this", "that", "my", "our", "march", "january", "february", "april", "may", "june", "july", "august", "september", "october", "november", "december", "today", "tomorrow", "friday", "monday", "i", "it"}:
            seen.add(org.lower())
            entities.append(org)
            details.append(ExtractedEntity(name=org, entity_type="organization", relation="RELATED_TO"))

    # Specific domain acronyms like CCTV
    for term, etype in [("CCTV", "project"), ("competitive programming", "learning_interest"), ("DSA", "learning_interest")]:
        if term.lower() in lower and term.lower() not in seen:
            seen.add(term.lower())
            entities.append(term)
            details.append(ExtractedEntity(name=term, entity_type="project" if etype == "project" else "fact", relation="RELATED_TO"))

    return entities, details


def _infer_topic_key(text: str, category: str, entities: list[str]) -> str:
    lower = text.lower()
    if "competitive programming" in lower or re.search(r"\bcp\b", lower) or "leetcode" in lower or "codeforces" in lower:
        return "competitive_programming_language"
    if "cctv" in lower or "surveillance" in lower:
        return "project_cctv_analytics"
    if any(k in lower for k in ["deploy", "kubernetes", "docker compose", "hosting"]):
        return "deployment_strategy"
    if any(k in lower for k in ["primary database", "database", "postgres", "mongodb", "mysql"]):
        return "database_choice"
    if any(k in lower for k in ["dark mode", "theme", "editor", "neovim", "vscode", "ide"]):
        return "tooling_preference"
    if entities:
        slug = re.sub(r"[^a-z0-9]+", "_", entities[0].lower()).strip("_")
        return f"{category}_{slug}"[:80]
    words = [w for w in re.findall(r"[a-z0-9]+", lower) if len(w) > 3][:3]
    return f"{category}_{'_'.join(words)}"[:80] if words else category


class LLMProvider(ABC):
    mode: str = "mock"
    provider_name: str = "mock"
    model_name: str = "mock-rule-engine"

    @abstractmethod
    def generate_chat(
        self,
        user_message: str,
        memories: list[dict[str, Any]],
        history: list[dict[str, str]],
    ) -> str:
        ...

    def stream_chat(
        self,
        user_message: str,
        memories: list[dict[str, Any]],
        history: list[dict[str, str]],
    ) -> Generator[str, None, None]:
        text = self.generate_chat(user_message, memories, history)
        words = text.split(" ")
        for idx, word in enumerate(words):
            yield word + ("" if idx == len(words) - 1 else " ")

    @abstractmethod
    def extract_memories(self, user_message: str) -> list[ExtractedMemoryCandidate]:
        ...


class MockLLMProvider(LLMProvider):
    """Clearly-labelled mock LLM provider for offline / unconfigured environments.

    Never claims to call Gemini or OpenAI; synthesizes grounded answers directly
    from retrieved memories and extracts durable memories with deterministic rules.
    """

    mode = "mock"
    provider_name = "mock"
    model_name = "memoryrag-demo-rule-engine"

    def extract_memories(self, user_message: str) -> list[ExtractedMemoryCandidate]:
        cleaned = user_message.strip()
        if len(cleaned) < 12:
            return []
        for pat in _FILLER_PATTERNS:
            if re.match(pat, cleaned, re.IGNORECASE):
                return []

        lower = cleaned.lower()
        # Split compound sentences moderately
        clauses = [c.strip() for c in re.split(r"(?<=[.!?])\s+|\s*;\s*", cleaned) if len(c.strip()) >= 12]
        if not clauses:
            clauses = [cleaned]

        candidates: list[ExtractedMemoryCandidate] = []
        for clause in clauses:
            cl = clause.lower()
            # Skip pure questions without declarative info
            if cl.endswith("?") and not any(m in cl for m in ["i am ", "i'm ", "i use ", "i switched ", "i prefer ", "remember ", "my project", "we decided"]):
                continue

            is_explicit = any(k in cl for k in ["remember that", "remember:", "please remember", "note that", "keep in mind", "don't forget"])
            is_temp = any(k in cl for k in ["today only", "for now", "temporarily", "right now only", "this afternoon", "tonight"])

            has_durable_signal = (
                is_explicit
                or any(
                    k in cl
                    for k in [
                        "i am building", "i'm building", "working on", "my project", "we are building",
                        "i use ", "i switched to", "i've switched to", "i moved to", "i migrated to", "switched from",
                        "i prefer ", "i like ", "i dislike ", "i hate ", "my favorite", "always use", "never use",
                        "decided to", "we chose ", "architecture uses", "using ",
                        "my goal is", "i want to learn", "i am learning", "i'm learning", "planning to",
                        "i work at", "my team", "deadline", "meeting on", "conference", "exam", "interview",
                        "my name is", "i live in", "i study", "based in", "my role is",
                    ]
                )
            )
            if not has_durable_signal:
                continue

            category = "fact"
            importance = 0.62
            if any(k in cl for k in ["building", "working on", "my project", "developing"]):
                category = "project"
                importance = 0.85
            elif any(k in cl for k in ["decided to", "we chose", "switched to", "migrated to", "moved to", "will use"]):
                category = "technical_decision"
                importance = 0.82
            elif any(k in cl for k in ["prefer", "like ", "favorite", "always use", "never use", "i use "]):
                category = "preference"
                importance = 0.76
            elif any(k in cl for k in ["goal is", "planning to", "aiming to", "want to build"]):
                category = "goal"
                importance = 0.78
            elif any(k in cl for k in ["learning", "studying", "course", "want to learn", "interested in"]):
                category = "learning_interest"
                importance = 0.70
            elif any(k in cl for k in ["deadline", "event", "meeting", "conference", "hackathon", "interview", "exam"]):
                category = "event"
                importance = 0.68
            elif any(k in cl for k in ["work at", "my team", "colleague", "manager", "partner"]):
                category = "relationship"
                importance = 0.72

            if is_explicit:
                importance = min(0.98, importance + 0.14)
            if is_temp:
                importance = max(0.25, importance - 0.25)

            entities, entity_details = _extract_entities_heuristic(clause)
            content = re.sub(r"^(?:please\s+)?(?:remember(?:\s+that)?|note\s+that|keep\s+in\s+mind\s+that)[:\s,]+", "", clause, flags=re.IGNORECASE).strip()
            if content and content[-1] not in ".!":
                content += "."

            topic_key = _infer_topic_key(content, category, entities)
            candidates.append(
                ExtractedMemoryCandidate(
                    content=content[0].upper() + content[1:] if content else content,
                    category=category,  # type: ignore[arg-type]
                    entities=entities,
                    entity_details=entity_details,
                    importance_score=round(importance, 2),
                    confidence_score=0.84 if is_explicit else 0.78,
                    statement_source="user_direct",
                    status="temporary" if is_temp else "current",
                    topic_key=topic_key,
                    is_explicit_remember=is_explicit,
                    is_temporary=is_temp,
                )
            )
        return candidates[:5]

    def generate_chat(
        self,
        user_message: str,
        memories: list[dict[str, Any]],
        history: list[dict[str, str]],
    ) -> str:
        lower = user_message.lower()
        current_mems = [m for m in memories if m.get("status") == "current"]
        historical_mems = [m for m in memories if m.get("status") in ("historical", "updated", "expired")]

        header_note = (
            "> **[Demo / Mock Mode]** No live LLM API key is configured. "
            "This response was synthesized locally from retrieved MemoryRAG records.\n\n"
        )

        if not memories:
            return (
                header_note
                + "I don't have any relevant long-term memories stored for this topic yet.\n\n"
                + f"I received: *\"{user_message.strip()}\"* — any durable facts, preferences, projects, or technical decisions you share will be extracted and saved automatically for future conversations."
            )

        # Build concise grounded answer
        lines = [header_note]
        if any(k in lower for k in ["continue", "resume", "pick up", "back to", "last time", "where were we"]):
            lines.append("Picking right up from what I remember across your previous conversations:\n")
        elif any(k in lower for k in ["changed", "switch", "before", "previously", "history", "update", "used to"]):
            lines.append("Here is what your temporal memory timeline shows:\n")
        else:
            lines.append("Based on your stored long-term memories, here is the relevant context:\n")

        if current_mems:
            lines.append("**Current Context**")
            for m in current_mems[:5]:
                src = m.get("source_conversation_title") or "Earlier conversation"
                ts = str(m.get("created_at", ""))[:10]
                badge = " *(direct)*" if m.get("statement_source") == "user_direct" else " *(inferred)*"
                lines.append(f"- {m['content']}{badge} — *{src}, {ts}*")
            lines.append("")

        if historical_mems:
            lines.append("**Previous / Historical Context**")
            for m in historical_mems[:3]:
                src = m.get("source_conversation_title") or "Earlier conversation"
                ts = str(m.get("created_at", ""))[:10]
                lines.append(f"- ~~{m['content']}~~ (`{m.get('status')}`) — *{src}, {ts}*")
            lines.append("")

        # Helpful next-step prompt grounded in the top entities
        entities: list[str] = []
        for m in current_mems[:4]:
            for e in m.get("entities", []):
                if e not in entities:
                    entities.append(e)
        if entities:
            ent_str = ", ".join(f"`{e}`" for e in entities[:6])
            lines.append(f"**Related entities retrieved:** {ent_str}\n")

        lines.append(
            "Configure `GEMINI_API_KEY` or `OPENAI_API_KEY` in the backend `.env` file to switch from this grounded local synthesizer to full generative responses."
        )
        return "\n".join(lines)


class GeminiLLMProvider(LLMProvider):
    mode = "real"
    provider_name = "gemini"

    def __init__(self, api_key: str, model_name: str):
        self._api_key = api_key
        self.model_name = model_name
        from google import genai  # type: ignore

        self._client = genai.Client(api_key=api_key)

    def _build_prompt(self, user_message: str, memories: list[dict[str, Any]], history: list[dict[str, str]]) -> str:
        mem_block = "\n".join(
            f"- [{m.get('status', 'current')} | {m.get('category', 'fact')} | {str(m.get('created_at', ''))[:10]} | conv={m.get('source_conversation_title', 'unknown')}] {m['content']}"
            for m in memories
        ) or "(No relevant memories retrieved.)"
        hist_block = "\n".join(f"{h['role'].upper()}: {h['content']}" for h in history[-6:])
        return (
            "You are MemoryRAG ('An AI That Remembers'), a thoughtful engineering assistant with persistent cross-conversation memory.\n"
            "Use the retrieved long-term memories accurately. Respect temporal states (`current` vs `historical`). Never fabricate memories.\n\n"
            f"RETRIEVED MEMORIES:\n{mem_block}\n\n"
            f"RECENT CONVERSATION:\n{hist_block}\n\n"
            f"USER: {user_message}"
        )

    def generate_chat(self, user_message: str, memories: list[dict[str, Any]], history: list[dict[str, str]]) -> str:
        prompt = self._build_prompt(user_message, memories, history)
        resp = self._client.models.generate_content(model=self.model_name, contents=prompt)
        return resp.text or ""

    def extract_memories(self, user_message: str) -> list[ExtractedMemoryCandidate]:
        prompt = f"{_EXTRACTION_SYSTEM_PROMPT}\n\nUSER MESSAGE:\n{user_message}"
        resp = self._client.models.generate_content(model=self.model_name, contents=prompt)
        return _parse_extraction_json(resp.text or "")


class OpenAILLMProvider(LLMProvider):
    mode = "real"
    provider_name = "openai"

    def __init__(self, api_key: str, model_name: str):
        self.model_name = model_name
        from openai import OpenAI  # type: ignore

        self._client = OpenAI(api_key=api_key)

    def generate_chat(self, user_message: str, memories: list[dict[str, Any]], history: list[dict[str, str]]) -> str:
        mem_block = "\n".join(
            f"- [{m.get('status', 'current')} | {m.get('category', 'fact')} | {str(m.get('created_at', ''))[:10]} | conv={m.get('source_conversation_title', 'unknown')}] {m['content']}"
            for m in memories
        ) or "(No relevant memories retrieved.)"
        messages: list[dict[str, str]] = [
            {
                "role": "system",
                "content": (
                    "You are MemoryRAG ('An AI That Remembers'), a thoughtful assistant with persistent cross-conversation memory. "
                    "Use retrieved memories naturally, respect temporal updates (current vs historical), and never invent facts.\n\n"
                    f"RETRIEVED MEMORIES:\n{mem_block}"
                ),
            }
        ]
        for h in history[-6:]:
            messages.append({"role": h["role"], "content": h["content"]})
        messages.append({"role": "user", "content": user_message})
        resp = self._client.chat.completions.create(model=self.model_name, messages=messages, temperature=0.3)
        return resp.choices[0].message.content or ""

    def extract_memories(self, user_message: str) -> list[ExtractedMemoryCandidate]:
        resp = self._client.chat.completions.create(
            model=self.model_name,
            messages=[
                {"role": "system", "content": _EXTRACTION_SYSTEM_PROMPT},
                {"role": "user", "content": user_message},
            ],
            temperature=0.0,
            response_format={"type": "json_object"},
        )
        return _parse_extraction_json(resp.choices[0].message.content or "")


def _parse_extraction_json(raw: str) -> list[ExtractedMemoryCandidate]:
    text = raw.strip()
    match = re.search(r"\{.*\}", text, re.DOTALL)
    if not match:
        return []
    try:
        payload = json.loads(match.group(0))
        items = payload.get("memories", [])
        valid: list[ExtractedMemoryCandidate] = []
        for item in items:
            try:
                valid.append(ExtractedMemoryCandidate.model_validate(item))
            except Exception:
                continue
        return valid
    except Exception:
        return []


def resolve_llm_provider(preferred_provider: str | None = None, preferred_model: str | None = None) -> LLMProvider:
    settings = get_settings()
    pref = (preferred_provider or settings.llm_provider or "auto").lower()

    if pref in ("auto", "gemini") and settings.gemini_api_key:
        model = preferred_model if preferred_model and preferred_model != "auto" else settings.gemini_model
        try:
            provider = GeminiLLMProvider(settings.gemini_api_key, model)
            integration_registry.register(
                ComponentStatus(
                    name="llm",
                    mode="real",
                    provider=f"gemini:{model}",
                    connected=True,
                    detail=f"Connected to Google Gemini ({model}).",
                )
            )
            return provider
        except Exception as exc:
            logger.warning(f"Gemini provider init failed: {exc}")

    if pref in ("auto", "openai") and settings.openai_api_key:
        model = preferred_model if preferred_model and preferred_model != "auto" else settings.openai_model
        try:
            provider = OpenAILLMProvider(settings.openai_api_key, model)
            integration_registry.register(
                ComponentStatus(
                    name="llm",
                    mode="real",
                    provider=f"openai:{model}",
                    connected=True,
                    detail=f"Connected to OpenAI ({model}).",
                )
            )
            return provider
        except Exception as exc:
            logger.warning(f"OpenAI provider init failed: {exc}")

    mock = MockLLMProvider()
    integration_registry.register(
        ComponentStatus(
            name="llm",
            mode="mock",
            provider=mock.model_name,
            connected=True,
            detail="No Gemini/OpenAI API key configured (or mock selected). Using clearly-labelled local rule-based synthesizer.",
            setup_hint="Configure a backend LLM provider credential and restart the backend to enable live inference.",
        )
    )
    return mock

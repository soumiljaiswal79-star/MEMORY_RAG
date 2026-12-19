from dataclasses import dataclass, field, asdict
from typing import Any


@dataclass
class ComponentStatus:
    name: str
    mode: str  # "real" | "mock" | "fallback"
    provider: str
    connected: bool
    detail: str
    setup_hint: str = ""

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class IntegrationRegistry:
    components: dict[str, ComponentStatus] = field(default_factory=dict)

    def register(self, status: ComponentStatus) -> None:
        self.components[status.name] = status

    def summary(self) -> dict[str, str]:
        return {name: f"{c.provider} ({c.mode})" for name, c in self.components.items()}

    def all_dicts(self) -> dict[str, dict[str, Any]]:
        return {name: c.to_dict() for name, c in self.components.items()}

    def any_mocked(self) -> bool:
        return any(c.mode != "real" for c in self.components.values())


integration_registry = IntegrationRegistry()

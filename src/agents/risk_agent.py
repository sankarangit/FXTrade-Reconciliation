from src.agents.spec import COMMON_CONTROL, AgentSpec

RISK = AgentSpec(
    name="risk_agent",
    purpose="Explain deterministic severity, score, impact, and approval requirement.",
    system_message="Explain the supplied deterministic risk output; never change or invent its values." + COMMON_CONTROL,
)

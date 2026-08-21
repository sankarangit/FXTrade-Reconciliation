from src.agents.spec import COMMON_CONTROL, AgentSpec

TRADE_MATCHING = AgentSpec(
    name="trade_matching_agent",
    purpose="Explain identity, pairing quality, and deterministic field breaks.",
    system_message="Explain the supplied deterministic trade comparison without recalculating it." + COMMON_CONTROL,
)

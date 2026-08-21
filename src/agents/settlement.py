from src.agents.spec import COMMON_CONTROL, AgentSpec

SETTLEMENT = AgentSpec(
    name="settlement_agent",
    purpose="Investigate value-date and approved-SSI evidence.",
    system_message="Interpret supplied dates, SSI master evidence, and settlement policy." + COMMON_CONTROL,
)

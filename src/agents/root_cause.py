from src.agents.spec import COMMON_CONTROL, AgentSpec

ROOT_CAUSE = AgentSpec(
    name="root_cause_agent",
    purpose="Rank plausible causes from specialist and historical evidence.",
    system_message="Classify the likely root cause, cite evidence IDs, and return UNKNOWN if evidence is insufficient." + COMMON_CONTROL,
)

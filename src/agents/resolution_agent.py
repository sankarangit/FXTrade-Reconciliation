from src.agents.spec import COMMON_CONTROL, AgentSpec

RESOLUTION = AgentSpec(
    name="resolution_agent",
    purpose="Recommend one controlled, whitelisted next action.",
    system_message="Recommend but never execute a correction. All actions require human approval." + COMMON_CONTROL,
)

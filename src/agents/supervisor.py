from src.agents.spec import COMMON_CONTROL, AgentSpec

SUPERVISOR = AgentSpec(
    name="supervisor_agent",
    purpose="Coordinate a bounded investigation and confirm evidence completeness.",
    system_message="Coordinate only the necessary specialists, cap the workflow, and synthesize completion." + COMMON_CONTROL,
)

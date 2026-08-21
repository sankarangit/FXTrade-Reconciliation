from src.agents.spec import COMMON_CONTROL, AgentSpec

FX_DOMAIN = AgentSpec(
    name="fx_domain_agent",
    purpose="Interpret FX Spot economics and market context.",
    system_message="Interpret pair convention, economics, rate, notional, and value-date evidence." + COMMON_CONTROL,
)

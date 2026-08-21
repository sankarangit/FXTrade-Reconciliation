from src.agents import ALL_AGENT_SPECS


def test_all_seven_named_agent_roles_exist_and_are_unique():
    names = [agent.name for agent in ALL_AGENT_SPECS]
    assert names == [
        "supervisor_agent",
        "trade_matching_agent",
        "fx_domain_agent",
        "settlement_agent",
        "risk_agent",
        "root_cause_agent",
        "resolution_agent",
    ]
    assert len(names) == len(set(names)) == 7


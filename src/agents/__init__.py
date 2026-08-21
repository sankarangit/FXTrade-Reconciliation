"""Narrow agent role specifications used by the bounded supervisor workflow."""

from src.agents.fx_domain import FX_DOMAIN
from src.agents.resolution_agent import RESOLUTION
from src.agents.risk_agent import RISK
from src.agents.root_cause import ROOT_CAUSE
from src.agents.settlement import SETTLEMENT
from src.agents.supervisor import SUPERVISOR
from src.agents.trade_matching import TRADE_MATCHING

ALL_AGENT_SPECS = [SUPERVISOR, TRADE_MATCHING, FX_DOMAIN, SETTLEMENT, RISK, ROOT_CAUSE, RESOLUTION]

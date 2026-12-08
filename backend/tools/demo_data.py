from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class DemoPageFixture:
    url: str
    title: str
    publisher: str
    published_date: str | None
    snippet: str
    text: str
    simulate_error: str | None = None  # e.g. "403", "404", "timeout", "paywall"


DEMO_TOPICS = [
    "Global Electric Vehicle Charging Infrastructure Market",
    "Global Grid-Scale Battery Storage Market",
    "Enterprise Generative AI Software Market",
]

EV_CHARGING_PAGES: list[DemoPageFixture] = [
    DemoPageFixture(
        url="https://www.iea.org/reports/global-ev-outlook-2026/charging-infrastructure",
        title="Global EV Outlook 2026: Public Charging Infrastructure Expansion",
        publisher="International Energy Agency (IEA)",
        published_date="2026-04-22",
        snippet="Global public EV charging points reached 5.4 million units in 2025, with fast chargers growing 42% year-over-year.",
        text=(
            "Global public EV charging infrastructure continued rapid expansion in 2025. "
            "According to IEA tracking, global public EV charging points reached 5.4 million units in 2025, "
            "representing a 34% increase over 2024 totals. Fast chargers accounted for 38% of all public "
            "installations worldwide in 2025, up from 33% two years earlier. China remained the largest "
            "single market with 3.2 million public charging points in 2025, while Europe surpassed 910,000 "
            "public chargers. The IEA Stated Policies Scenario projects global public charging stock could "
            "reach 15.2 million points by 2030 to support accelerating passenger and commercial fleet electrification."
        ),
    ),
    DemoPageFixture(
        url="https://afdc.energy.gov/fuels/electricity_infrastructure_2026",
        title="U.S. Public Electric Vehicle Charging Network Deployment Report",
        publisher="U.S. Department of Energy",
        published_date="2026-06-10",
        snippet="U.S. public EV charging ports totaled 218,000 in Q1 2026, supported by $7.5 billion in NEVI federal funding.",
        text=(
            "Federal and private investments accelerated U.S. charging buildout across highway corridors. "
            "As of Q1 2026, the U.S. hosted 218,000 public EV charging ports across 76,500 station locations. "
            "DC fast charging ports reached 54,000 units in Q1 2026, marking 29% annual growth. "
            "The National Electric Vehicle Infrastructure (NEVI) Formula Program allocated $7.5 billion in "
            "federal funding through 2026 to deploy 500,000 public chargers nationwide by 2030. "
            "Grid interconnection lead times of 12 to 18 months remain a primary deployment bottleneck for "
            "high-power corridor stations exceeding 350 kW."
        ),
    ),
    DemoPageFixture(
        url="https://ec.europa.eu/transport/clean-mobility/afir-2026-progress",
        title="Alternative Fuels Infrastructure Regulation (AFIR) 2026 Compliance Assessment",
        publisher="European Commission",
        published_date="2026-03-18",
        snippet="EU member states reached 1,040,000 public charging points in 2025, though grid permitting delays persist.",
        text=(
            "Under the Alternative Fuels Infrastructure Regulation, EU-27 member states expanded public "
            "charging availability throughout 2025. Total European Union public charging points reached "
            "1,040,000 units in 2025 across all member states. The Netherlands, Germany, and France "
            "accounted for 61% of total EU installations in 2025. AFIR mandates fast-charging hubs of "
            "at least 400 kW every 60 kilometers along the TEN-T core road network by 2026. "
            "Wholesale transformer lead times and local distribution grid congestion were cited by 48% "
            "of national regulators as key risks to 2027 compliance."
        ),
    ),
    DemoPageFixture(
        url="https://www.grandviewresearch.com/industry-analysis/electric-vehicle-charging-infrastructure-market",
        title="Electric Vehicle Charging Infrastructure Market Size & Forecast 2025-2030",
        publisher="Grand View Research",
        published_date="2026-02-14",
        snippet="The global EV charging infrastructure market was valued at $34.8 billion in 2025 and is projected to reach $121.4 billion by 2030 at a 28.4% CAGR.",
        text=(
            "Market revenue expanded significantly across hardware, software, and installation services. "
            "The global EV charging infrastructure market size was valued at $34.8 billion in 2025. "
            "Revenue is projected to grow at a compound annual growth rate (CAGR) of 28.4% from 2026 to 2030, "
            "reaching $121.4 billion by 2030. Commercial charging stations captured 74% of global market "
            "revenue in 2025 due to fleet depot electrification and retail hub deployments. "
            "Hardware manufacturing accounted for 62% of total market revenue in 2025, while networked "
            "charging management software represented the fastest-growing segment."
        ),
    ),
    DemoPageFixture(
        url="https://www.mckinsey.com/industries/automotive-and-assembly/our-insights/ev-charging-economics-2026",
        title="Charging Ahead: Global EV Infrastructure Economics and Market Outlook",
        publisher="McKinsey & Company",
        published_date="2026-05-05",
        snippet="Global EV charging infrastructure revenue reached $33.2 billion in 2025 and could hit $96.0 billion by 2030 (23.6% CAGR).",
        text=(
            "Utilization and hardware cost curves are reshaping charging operator unit economics. "
            "McKinsey estimates the global EV charging infrastructure market generated $33.2 billion in 2025, "
            "with total market revenue projected to reach $96.0 billion by 2030 at a 23.6% CAGR. "
            "Leading charge point operators including Tesla Supercharger, ChargePoint, BYD, State Grid, "
            "and ABB E-mobility lead global hardware and network share. Public DC fast-charger utilization "
            "in mature European hubs averaged 18.5% in 2025, exceeding the 14% threshold typically required "
            "for station-level EBITDA breakeven."
        ),
    ),
    DemoPageFixture(
        url="https://www.reuters.com/business/autos-transportation/ev-charging-consolidation-2026-07-12/",
        title="EV Charging Operators Accelerate Consolidation as Copper and Grid Costs Rise",
        publisher="Reuters",
        published_date="2026-07-12",
        snippet="M&A activity among North American and European charging networks rose 27% in H1 2026 amid rising equipment theft and grid costs.",
        text=(
            "Capital-intensive buildouts are driving consolidation across independent charging operators. "
            "Mergers and acquisitions among North American and European charging networks rose 27% in H1 2026 "
            "compared with the prior year period. Average hardware and installation cost for a 150 kW "
            "dual-port DC fast charger stood at $115,000 in 2025 across North America. "
            "Industry executives cited copper cable vandalism, transformer shortages, and utility demand "
            "charges as primary margin headwinds across suburban corridors."
        ),
    ),
    DemoPageFixture(
        url="https://www.bloomberg.com/news/articles/2024-03-10/ev-charger-utilization-survey",
        title="Early EV Charger Utilization Patterns Across Urban Corridors",
        publisher="Bloomberg",
        published_date="2024-03-10",
        snippet="Legacy 2024 study noting 11.2% average charger uptime losses due to payment terminal faults.",
        text=(
            "Early reliability audits highlighted software and payment terminal failures across public sites. "
            "A 2024 corridor survey found 11.2% of public fast-charging attempts failed due to payment or "
            "connectivity faults in 2023. Operators subsequently rolled out Plug-and-Charge ISO 15118 protocols."
        ),
    ),
    DemoPageFixture(
        url="https://www.statista.com/archive/ev-chargers-2019-baseline",
        title="Historical Global EV Charging Baseline 2019",
        publisher="Statista",
        published_date="2019-11-04",
        snippet="Historical 2019 baseline showing 862,000 public chargers worldwide.",
        text=(
            "In 2019, global public EV charging infrastructure totaled 862,000 units worldwide. "
            "Slow AC chargers represented 71% of installations in 2019."
        ),
    ),
    DemoPageFixture(
        url="https://medium.com/@ev-enthusiast/why-chargers-will-10x-overnight-2026",
        title="Why EV Chargers Could Grow 10x Overnight (Opinion Blog)",
        publisher="Medium",
        published_date="2026-08-01",
        snippet="Blog post speculating 900% charger expansion by 2028.",
        text=(
            "In my personal opinion, EV charging stocks could see 900% revenue growth by 2028 as "
            "every coffee shop installs 10 ultra-fast chargers."
        ),
    ),
    DemoPageFixture(
        url="https://www.reuters.com/syndicated-mirror/ev-charging-consolidation-copy",
        title="EV Charging Operators Accelerate Consolidation (Syndicated Copy)",
        publisher="Reuters",
        published_date="2026-07-12",
        snippet="Syndicated copy of Reuters EV charging report.",
        text=(
            "Capital-intensive buildouts are driving consolidation across independent charging operators. "
            "Mergers and acquisitions among North American and European charging networks rose 27% in H1 2026 "
            "compared with the prior year period. Average hardware and installation cost for a 150 kW "
            "dual-port DC fast charger stood at $115,000 in 2025 across North America. "
            "Industry executives cited copper cable vandalism, transformer shortages, and utility demand "
            "charges as primary margin headwinds across suburban corridors."
        ),
    ),
    DemoPageFixture(
        url="https://www.ft.com/content/ev-charging-grid-bottlenecks-paywall",
        title="European Grid Bottlenecks Threaten EV Charging Rollout",
        publisher="Financial Times",
        published_date="2026-05-19",
        snippet="Paywalled FT investigation into European grid queues.",
        text="",
        simulate_error="403",
    ),
    DemoPageFixture(
        url="https://www.spglobal.com/mobility/dead-link-charging-2026",
        title="S&P Global Mobility 2026 Charging Outlook",
        publisher="S&P Global",
        published_date="2026-01-15",
        snippet="Archived report link.",
        text="",
        simulate_error="404",
    ),
]

BESS_PAGES: list[DemoPageFixture] = [
    DemoPageFixture(
        url="https://www.iea.org/reports/batteries-and-secure-energy-transitions-2026",
        title="Batteries and Secure Energy Transitions 2026",
        publisher="International Energy Agency (IEA)",
        published_date="2026-04-10",
        snippet="Global utility-scale battery storage additions reached 95 GW in 2025, lifting cumulative grid capacity to 190 GW.",
        text=(
            "Battery energy storage systems became the fastest-growing clean power flexibility technology in 2025. "
            "Global utility-scale battery storage additions reached 95 GW in 2025, lifting cumulative grid-scale "
            "installed capacity to 190 GW worldwide. Lithium iron phosphate (LFP) chemistry accounted for 84% of "
            "new stationary storage deployments in 2025 due to lower thermal runaway risk and longer cycle life. "
            "Turnkey lithium-ion utility storage system costs declined 21% in 2025 compared with 2024."
        ),
    ),
    DemoPageFixture(
        url="https://www.eia.gov/todayinenergy/detail.php?id=bess-2026",
        title="U.S. Utility-Scale Battery Storage Capacity Surpasses 42 GW in Early 2026",
        publisher="U.S. Energy Information Administration",
        published_date="2026-05-14",
        snippet="U.S. utility-scale battery capacity hit 42.3 GW in Q1 2026, led by Texas and California.",
        text=(
            "U.S. grid operators added record battery storage capacity to integrate solar and wind generation. "
            "U.S. utility-scale battery storage capacity reached 42.3 GW in Q1 2026, up 58% year-over-year. "
            "Texas (ERCOT) and California (CAISO) together represented 68% of total U.S. battery storage capacity "
            "in Q1 2026. Developers plan an additional 18.5 GW of grid battery installations during full-year 2026."
        ),
    ),
    DemoPageFixture(
        url="https://www.grandviewresearch.com/industry-analysis/battery-energy-storage-system-market",
        title="Battery Energy Storage System Market Size & Forecast 2025-2030",
        publisher="Grand View Research",
        published_date="2026-03-01",
        snippet="The global BESS market was valued at $26.4 billion in 2025 and is forecast to reach $82.5 billion by 2030 (25.6% CAGR).",
        text=(
            "Falling cell prices and grid ancillary service revenues accelerated global BESS adoption. "
            "The global battery energy storage system market was valued at $26.4 billion in 2025. "
            "Analysts project market revenue to reach $82.5 billion by 2030, expanding at a 25.6% CAGR "
            "from 2026 to 2030. Front-of-the-meter utility installations captured 78% of global revenue in 2025."
        ),
    ),
    DemoPageFixture(
        url="https://www.mckinsey.com/industries/electric-power-and-natural-gas/our-insights/bess-market-2026",
        title="Global Grid Battery Storage Market Outlook 2026",
        publisher="McKinsey & Company",
        published_date="2026-06-02",
        snippet="McKinsey pegs global BESS revenue at $24.8 billion in 2025 and $64.0 billion by 2030 (20.9% CAGR).",
        text=(
            "System integrators including Tesla Energy, Sungrow, Fluence, BYD, and CATL led global shipments. "
            "McKinsey estimates the global BESS market generated $24.8 billion in 2025 and is projected to "
            "reach $64.0 billion by 2030 at a 20.9% CAGR. Interconnection queues exceeding 36 months in major "
            "North American transmission zones remain the largest bottleneck for project delivery."
        ),
    ),
    DemoPageFixture(
        url="https://www.reuters.com/business/energy/battery-storage-cell-prices-2026/",
        title="Grid Battery Pack Prices Fall as LFP Supply Expands",
        publisher="Reuters",
        published_date="2026-07-20",
        snippet="Average turnkey 4-hour BESS system prices fell to $165/kWh in 2025.",
        text=(
            "Oversupply in lithium-ion cell manufacturing drove steep cost deflation for utilities. "
            "Average turnkey 4-hour utility BESS system prices fell to $165 per kWh in 2025, down from "
            "$210 per kWh in 2024. Longer-duration 8-hour storage pilots gained policy backing in Europe."
        ),
    ),
    DemoPageFixture(
        url="https://www.nrel.gov/analysis/bess-cost-projections-2026.html",
        title="NREL Utility-Scale Battery Storage Cost and Performance Benchmark",
        publisher="NREL",
        published_date="2026-02-28",
        snippet="NREL reports round-trip efficiency of 86% for 4-hour lithium-ion utility systems in 2025.",
        text=(
            "Engineering benchmarks from NREL show steady operational improvements across utility storage fleets. "
            "Commercial 4-hour lithium-ion utility systems achieved 86% round-trip efficiency in 2025 "
            "with typical 15-year augmentation schedules."
        ),
    ),
]

GENAI_PAGES: list[DemoPageFixture] = [
    DemoPageFixture(
        url="https://www.gartner.com/en/newsroom/press-releases/2026-enterprise-genai-spending",
        title="Gartner Forecasts Enterprise Generative AI Software Spending 2025-2029",
        publisher="Gartner",
        published_date="2026-04-18",
        snippet="Global enterprise GenAI software spending reached $46.2 billion in 2025 and is forecast to reach $148.0 billion by 2029 (33.8% CAGR).",
        text=(
            "Enterprise software budgets continued shifting rapidly toward AI-native workflows in 2025. "
            "Global enterprise generative AI software spending reached $46.2 billion in 2025. "
            "Gartner forecasts enterprise GenAI software revenue to reach $148.0 billion by 2029, "
            "representing a 33.8% CAGR over the 2025-2029 forecast period. Coding assistants and "
            "customer-service copilots captured 44% of enterprise GenAI seat licenses in 2025."
        ),
    ),
    DemoPageFixture(
        url="https://www.idc.com/getdoc.jsp?containerId=genai-enterprise-2026",
        title="IDC Worldwide Enterprise AI Platforms and Applications Tracker",
        publisher="IDC",
        published_date="2026-05-22",
        snippet="IDC estimates enterprise GenAI software revenue at $41.5 billion in 2025 and $115.0 billion by 2029 (29.0% CAGR).",
        text=(
            "Enterprise buyers prioritized governed retrieval-augmented generation and agentic workflows. "
            "IDC estimates global enterprise generative AI software revenue totaled $41.5 billion in 2025 "
            "and is projected to reach $115.0 billion by 2029 at a 29.0% CAGR. "
            "Leading platform vendors include Microsoft, OpenAI, Google Cloud, Anthropic, AWS, and Salesforce."
        ),
    ),
    DemoPageFixture(
        url="https://www.mckinsey.com/capabilities/quantumblack/our-insights/state-of-ai-2026",
        title="The State of AI in 2026: Enterprise Adoption and ROI",
        publisher="McKinsey & Company",
        published_date="2026-06-11",
        snippet="72% of surveyed enterprises deployed GenAI in at least one business function in 2025, though 39% cited data governance as the top barrier.",
        text=(
            "Survey data from 1,400 global enterprises shows broad experimentation transitioning to production. "
            "In 2025, 72% of surveyed enterprises deployed generative AI in at least one business function, "
            "up from 55% in 2024. However, 39% of respondents cited data governance, hallucination risk, "
            "and security compliance as the primary barriers to scaling autonomous agents."
        ),
    ),
    DemoPageFixture(
        url="https://www.sec.gov/Archives/edgar/data/enterprise-ai-filings-2026",
        title="SEC 10-K Aggregate Cloud & AI Revenue Disclosures 2025",
        publisher="U.S. SEC EDGAR Filings",
        published_date="2026-02-20",
        snippet="Major U.S. hyperscalers reported 31% year-over-year AI infrastructure and platform services growth in FY2025.",
        text=(
            "Annual Form 10-K filings confirm strong enterprise demand for AI cloud services. "
            "Top three U.S. hyperscalers reported 31% year-over-year growth in AI-attributed cloud and "
            "platform services revenue in FY2025. Capital expenditures for AI data centers exceeded "
            "$240 billion across reporting hyperscalers in FY2025."
        ),
    ),
    DemoPageFixture(
        url="https://www.nist.gov/itl/ai-risk-management-adoption-2026",
        title="NIST AI Risk Management Framework Enterprise Compliance Benchmark",
        publisher="NIST",
        published_date="2026-03-30",
        snippet="58% of regulated U.S. financial and healthcare firms adopted NIST AI RMF controls by Q1 2026.",
        text=(
            "Regulatory scrutiny has accelerated standardized AI auditing across critical sectors. "
            "By Q1 2026, 58% of surveyed U.S. financial and healthcare enterprises had adopted "
            "NIST AI Risk Management Framework controls for production model governance."
        ),
    ),
    DemoPageFixture(
        url="https://www.reuters.com/technology/enterprise-ai-inference-costs-2026/",
        title="Enterprise AI Inference Costs Drop 62% as Small Models Gain Ground",
        publisher="Reuters",
        published_date="2026-07-08",
        snippet="Token inference costs for enterprise workloads fell 62% between 2024 and 2025.",
        text=(
            "Hardware competition and model distillation sharply lowered enterprise operating costs. "
            "Median enterprise token inference costs declined 62% between 2024 and 2025, enabling "
            "broader deployment of multi-step agentic pipelines."
        ),
    ),
]


def get_demo_pages_for_topic(topic: str) -> list[DemoPageFixture]:
    lower = topic.lower()
    if any(k in lower for k in ("battery", "bess", "storage", "grid")):
        return BESS_PAGES
    if any(k in lower for k in ("ai", "genai", "generative", "software", "llm")):
        return GENAI_PAGES
    if any(k in lower for k in ("ev", "charging", "electric vehicle", "charger")):
        return EV_CHARGING_PAGES
    # Default fallback returns EV Charging Infrastructure dataset or adapted multi-source set
    return EV_CHARGING_PAGES

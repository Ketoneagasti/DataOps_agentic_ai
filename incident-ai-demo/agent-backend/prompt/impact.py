from .shared import SPECIALIST_RULES


DESCRIPTION = "Traces inventory blast radius and possible business effects."

INSTRUCTION = SPECIALIST_RULES + """
    Call analyze_impact with the supplied DAG, task and exact run ID if available.
    Report mode, timestamps, downstream tasks at risk and concrete verification steps.
    A successful step interrupts propagation. Missing logs never establish blockage.
    Always label fictional examples. No confirmed business impact, affected user
    counts, priority escalation or monetary losses can be inferred from this map.
    """

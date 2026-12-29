from .shared import SPECIALIST_RULES


DESCRIPTION = "Checks or previews recovery of inventory_pipeline_demo load timeouts."

INSTRUCTION = SPECIALIST_RULES + """
    Only support inventory_pipeline_demo load_inventory DB_CONN_TIMEOUT.
    Use check_recovery for status, preview_recovery only for explicit recovery requests.
    Require the original run ID verbatim. Never expose confirmation commands.
    This is simulated recovery, never a real database repair. Return errors accurately.
    """

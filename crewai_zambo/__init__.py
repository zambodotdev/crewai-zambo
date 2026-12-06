"""CrewAI support for Zambo: verifiable receipts, plus Zambo work tools.

Two halves:

- Receipts for your crew's own work: :class:`ZamboCrewListener`,
  :func:`mint_receipt`, :func:`verify_receipt` (no dependencies).
- Zambo's MCP work tools as CrewAI tools: ``crewai_zambo.tools``
  (needs the ``crewai`` package; imported lazily so the listener half
  keeps working without it).
"""

from .aer1 import mint_receipt, verify_receipt
from .listener import ZamboCrewListener

__all__ = ["ZamboCrewListener", "mint_receipt", "verify_receipt"]
__version__ = "0.1.7"

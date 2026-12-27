"""SphinxGo integration for Crusaders.

* :class:`SphinxClient` -- a standard-library REST client.
* :class:`SphinxExpert` -- an ``Expert`` backed by Sphinx's approval queue.
* :class:`SphinxObserver` -- writes handover events to the capture chain.
* Two mediators derived from approval metadata.

Importing this package performs no network IO.
"""

from __future__ import annotations

from .client import DecisionResult, SphinxClient, SphinxError, SphinxUnavailable
from .expert import SphinxExpert
from .mediators import HumanReviewLatencyMediator, ReviewerAgreementMediator
from .observer import SphinxObserver
from .plugin import plugin_spec

__version__ = "0.1.0"

__all__ = [
    "DecisionResult",
    "HumanReviewLatencyMediator",
    "ReviewerAgreementMediator",
    "SphinxClient",
    "SphinxError",
    "SphinxExpert",
    "SphinxObserver",
    "SphinxUnavailable",
    "plugin_spec",
    "__version__",
]

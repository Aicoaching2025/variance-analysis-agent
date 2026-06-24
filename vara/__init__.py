"""Variance Analysis & Root-Cause Agent (vara).

An agentic layer over forecast-vs-actuals finance data:
  detect  -> find KPIs that diverged from forecast (deterministic stats)
  diagnose-> drill across segment/region/channel to localize the driver
  route   -> assign each finding to a stakeholder with a severity
  narrate -> exec-ready explanation (Anthropic Claude, template fallback)
  report  -> JSON + self-contained HTML variance brief

The math is deterministic; the LLM only explains and routes. App 5 capstone of
the data-science portfolio -- reuses the navy/cyan stakeholder design system.
"""

__version__ = "0.1.0"

from .detect import Variance, detect_variances
from .diagnose import Diagnosis  # the diagnose() fn lives at vara.diagnose.diagnose
from .route import Routing, route_finding

__all__ = [
    "Variance",
    "detect_variances",
    "Diagnosis",
    "Routing",
    "route_finding",
    "__version__",
]

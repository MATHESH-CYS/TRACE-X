from pathlib import Path

from app.core.config import get_settings
from app.db.base import Base
from app.db.session import engine

# Import ORM models so SQLAlchemy registers table metadata before create_all.
from app.models.analysis import (  # noqa: F401
    AnalysisRun,
    Entity,
    EntityOccurrence,
    UnifiedEvidenceRecord,
)
from app.models.case import Case  # noqa: F401
from app.models.correlation import (  # noqa: F401
    CorrelationRule,
    Relationship,
    RelationshipOccurrence,
)
from app.models.evidence import EvidenceItem  # noqa: F401
from app.models.report import ReportRecord  # noqa: F401
from app.models.timeline_findings import (  # noqa: F401
    DetectionRule,
    Finding,
    TimelineEvent,
)


def init_db() -> None:
    """Create missing database tables non-destructively and ensure storage exists."""
    Base.metadata.create_all(bind=engine)

    settings = get_settings()
    storage_path = Path(settings.STORAGE_DIR)
    if not storage_path.is_absolute():
        backend_root = Path(__file__).resolve().parents[2]
        storage_path = (backend_root / storage_path).resolve()
    storage_path.mkdir(parents=True, exist_ok=True)

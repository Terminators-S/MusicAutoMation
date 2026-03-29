from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from typing import Optional, List, Dict, Any


@dataclass
class QueueJob:
    job_id: str
    track: str
    source_path: str
    profile: str
    status: str = "pending"
    stage: str = "Awaiting Jobs"
    progress: str = "Queued"
    duration: str = "-"
    output_path: str = "-"
    result: str = "Pending"
    transcript_state: str = "Pending"
    updated: datetime = field(default_factory=datetime.now)
    timeline: List[str] = field(default_factory=list)
    error: Optional[str] = None

    def to_row(self) -> Dict[str, Any]:
        return {
            "job_id": self.job_id,
            "track": self.track,
            "source_path": self.source_path,
            "profile": self.profile,
            "status": self.status,
            "stage": self.stage,
            "progress": self.progress,
            "duration": self.duration,
            "output_path": self.output_path,
            "result": self.result,
            "transcript_state": self.transcript_state,
            "updated": self.updated.strftime("%Y-%m-%d %H:%M:%S"),
            "timeline": list(self.timeline),
            "error": self.error,
        }


@dataclass
class LogEvent:
    timestamp: str
    level: str
    message: str
    stage: str = "-"
    track: str = "-"


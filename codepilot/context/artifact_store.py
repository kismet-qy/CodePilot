"""
ArtifactStore - stores large content as files, returns artifact IDs for prompt injection.
"""

from __future__ import annotations

import hashlib
import time
from pathlib import Path
from typing import Any


class ArtifactStore:
    """Stores large content blocks as artifacts on disk."""

    def __init__(self, artifacts_dir: Path) -> None:
        self.artifacts_dir = Path(artifacts_dir)
        self.artifacts_dir.mkdir(parents=True, exist_ok=True)
        self._index: dict[str, dict[str, Any]] = {}

    def save_artifact(self, kind: str, content: str, metadata: dict[str, Any] = None) -> str:
        """Save content as an artifact. Returns artifact_id."""
        artifact_id = self._generate_id(kind, content)
        file_path = self.artifacts_dir / f"{artifact_id}.md"

        header = f"# Artifact: {artifact_id}\n"
        header += f"Kind: {kind}\n"
        header += f"Created: {time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime())}\n"
        if metadata:
            for k, v in metadata.items():
                header += f"{k}: {v}\n"
        header += "\n---\n\n"

        file_path.write_text(header + content, encoding="utf-8")

        self._index[artifact_id] = {
            "kind": kind,
            "size": len(content),
            "file": str(file_path),
            **(metadata or {}),
        }
        return artifact_id

    def load_artifact(self, artifact_id: str) -> str:
        """Load an artifact's content."""
        file_path = self.artifacts_dir / f"{artifact_id}.md"
        if not file_path.exists():
            return f"# Artifact not found: {artifact_id}"
        content = file_path.read_text(encoding="utf-8")
        # Strip header
        parts = content.split("\n---\n\n", 1)
        return parts[1] if len(parts) > 1 else content

    def summarize_artifact(self, artifact_id: str) -> str:
        """Get a summary of an artifact."""
        content = self.load_artifact(artifact_id)
        if len(content) <= 500:
            return content
        return content[:500] + f"\n\n... ({len(content)} chars total, truncated)"

    def list_artifacts(self, task_id: str = "") -> list[dict[str, Any]]:
        """List all artifacts with metadata."""
        results = []
        for aid, meta in self._index.items():
            if not task_id or aid.startswith(task_id):
                results.append({"artifact_id": aid, **meta})
        return sorted(results, key=lambda x: x.get("size", 0), reverse=True)

    def get_stats(self) -> dict[str, Any]:
        """Get aggregate stats about stored artifacts."""
        artifacts = self.list_artifacts()
        total_size = sum(a.get("size", 0) for a in artifacts)
        kinds = {}
        for a in artifacts:
            k = a.get("kind", "unknown")
            kinds[k] = kinds.get(k, 0) + 1
        return {
            "total_artifacts": len(artifacts),
            "total_size": total_size,
            "by_kind": kinds,
            "largest": artifacts[0] if artifacts else None,
        }

    @staticmethod
    def _generate_id(kind: str, content: str) -> str:
        """Generate a unique artifact ID."""
        hash_input = f"{kind}:{content[:100]}:{time.time()}"
        hash_val = hashlib.md5(hash_input.encode()).hexdigest()[:12]
        return f"art_{kind}_{hash_val}"

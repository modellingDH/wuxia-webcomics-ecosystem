"""Zero-API-key Antigravity semantic batch I/O."""

from webnovels.semantic.batch_io import (
    SemanticEdgeJudgment,
    export_comment_batch,
    import_comment_judgments,
    resolve_comment_candidates_locally,
)

__all__ = [
    "SemanticEdgeJudgment",
    "export_comment_batch",
    "import_comment_judgments",
    "resolve_comment_candidates_locally",
]

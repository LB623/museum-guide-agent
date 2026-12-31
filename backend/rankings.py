"""Opt-in, request-local diagnostics for offline ASGI replay."""
from contextvars import ContextVar
from math import isfinite


TOP_K = 5
# asyncio.to_thread inherits this request's context. Normal requests have no sink.
capture = ContextVar("recognition_rankings", default=None)


def record_references(stage, refs, ranked, scores):
    trace = capture.get()
    if trace is not None:
        trace[stage] = [
            dict(artifact_id=refs[i].artifact_id, ref_id=refs[i].id, score=float(scores[i]))
            for i in ranked[:TOP_K] if isfinite(scores[i])
        ]

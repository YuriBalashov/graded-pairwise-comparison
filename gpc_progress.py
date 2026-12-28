"""Portable version 4 checkpoints. Compression is for casual concealment only.

The unkeyed checksum catches accidental damage. It cannot authenticate a file.
No source strings, workbook bytes, server credentials or random seed are serialized.
"""
from __future__ import annotations

import base64
import time
import math
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from hashlib import sha256
import json
import re
import secrets
import zlib

from gpc_core import build_display_orders, default_descriptions, score_values, validate_points, valid_comment

VERSION = "GPC/4"
LIMIT = 8 * 1024 * 1024


def now():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


@dataclass
class Review:
    fingerprint: str
    experiment: str
    ids: list[str]
    orders: dict[str, bool]
    scores: dict[str, int | None]
    visited: dict[str, bool]
    identical: dict[str, bool]
    points: int
    descriptions: dict[int, str]
    cursor: int
    revision: int
    updated: str
    comments: dict[str, str]
    content_version: int
    timing: str
    elapsed_seconds: float | None

    @property
    def completed(self):
        return sum(value is not None for value in self.scores.values())

    @property
    def progress_counts(self):
        """Never presented, presented without a judgment, explicitly recorded."""
        shown = sum(self.visited.values())
        done = self.completed
        return len(self.ids) - shown, shown - done, done

    def classification(self, key):
        if not self.visited[key]:
            return "unvisited"
        score = self.scores[key]
        if score is None:
            return "visited_unscored"
        text = "identical" if self.identical[key] else "nonidentical"
        return text + ("_zero" if score == 0 else "_nonzero")

    @property
    def flagged_ids(self):
        return [k for k in self.ids if self.classification(k) == "identical_nonzero"]

    def record(self, index, value, comment=None):
        if index != self.cursor or type(value) is not int or value not in score_values(self.points):
            raise ValueError("Check the active segment and score before recording.")
        key = self.ids[index]
        if not self.visited[key]:
            raise ValueError("Wait for the comparison to appear before recording.")
        if self.timing in ("paused", "waiting"):
            raise ValueError("Resume the review before recording.")
        if comment is None:
            comment = self.comments[key]
        if not valid_comment(comment):
            raise ValueError("Use at most 250 characters and remove unsupported control characters.")
        changed = value != self.scores[key]
        if not changed and self.comments[key] == comment:
            return False
        self.scores[key] = value
        self.comments[key] = comment
        self.revision += int(changed)
        self.content_version += 1
        self.updated = now()
        return True


def timer_transition(review, start, action, clock=time.monotonic):
    """The running anchor belongs only to the live session, never to a file."""
    if (review.timing, action) in (("waiting", "visible"), ("paused", "resume")):
        review.timing = "running"
        return clock()
    if review.timing == "running" and action in ("pause", "finish"):
        review.elapsed_seconds = covered(review, start, clock)
        review.timing = "paused" if action == "pause" else "complete"
        return None
    return start


def covered(review, start, clock=time.monotonic):
    if review.timing != "running":
        return review.elapsed_seconds
    return (review.elapsed_seconds or 0.0) + max(0.0, clock() - start)


def new_review(fingerprint, records, points=5, descriptions=None, timed=False):
    ids = [r["id"] for r in records]
    return Review(fingerprint, secrets.token_hex(16), ids,
                  build_display_orders(records, secrets.token_hex(16)),
                  dict.fromkeys(ids), dict.fromkeys(ids, False),
                  {r["id"]: r["t1"] == r["t2"] for r in records},
                  points, descriptions or default_descriptions(points),
                  0, 0, now(), dict.fromkeys(ids, ""), 0, "waiting" if timed else "disabled", None)


def _unique(pairs):
    obj = dict(pairs)
    if len(obj) != len(pairs):
        raise ValueError
    return obj


def _require(condition):
    if not condition:
        raise ValueError


def _pack(obj):
    return json.dumps(obj, ensure_ascii=False, separators=(",", ":"), allow_nan=False).encode("utf-8")


def judgment_signature(review, include_comments=True):
    """A cursor move does not create a new revision. Conflicting scores or sides do."""
    rows = [(key, review.orders[key], review.scores[key], review.comments[key] if include_comments else None)
            for key in review.ids]
    return sha256(_pack([review.fingerprint, review.revision, review.points, sorted(review.descriptions.items()), rows])).digest()


def make_progress_payload(review, start=None, clock=time.monotonic):
    raw = _pack(dict(asdict(review), flagged_ids=review.flagged_ids,
                     elapsed_seconds=covered(review, start, clock)))
    if len(raw) > LIMIT:
        raise ValueError("Progress is too large for the supported review size.")
    encoded = base64.b64encode(zlib.compress(raw)).decode("ascii")
    result = _pack({"format": VERSION, "data": encoded, "checksum": sha256(raw).hexdigest()})
    if len(result) > LIMIT:
        raise ValueError("Progress is too large for the supported review size.")
    return result


def _decode(data):
    _require(0 < len(data) <= LIMIT)
    outer = json.loads(data.decode("utf-8"), object_pairs_hook=_unique)
    _require(type(outer) is dict and set(outer) == {"format", "data", "checksum"})
    _require(outer["format"] in (VERSION, "GPC/3") and type(outer["data"]) is str)
    compressed = base64.b64decode(outer["data"], validate=True)
    decoder = zlib.decompressobj()
    raw = decoder.decompress(compressed, LIMIT + 1)
    _require(decoder.eof and not decoder.unused_data and len(raw) <= LIMIT)
    _require(sha256(raw).hexdigest() == outer["checksum"])
    obj = json.loads(raw.decode("utf-8"), object_pairs_hook=_unique)
    fields = set(Review.__dataclass_fields__) | {"flagged_ids"}
    legacy = outer["format"] == "GPC/3"
    if legacy:
        fields -= {"content_version", "comments", "timing", "elapsed_seconds"}
    _require(type(obj) is dict and set(obj) == fields)
    return obj, legacy


def read_progress_payload(data, active, admin=False):
    """Return an independent candidate. Never mutate a live review during validation."""
    try:
        obj, legacy = _decode(data)
        _require(type(obj["fingerprint"]) is str and type(obj["experiment"]) is str)
        _require(re.fullmatch("[0-9a-f]{32}", obj["experiment"]))
        _require(type(obj["ids"]) is list and all(type(x) is str for x in obj["ids"]))
        keys = set(obj["ids"])
        _require(len(keys) == len(obj["ids"]))
        for field in ("orders", "visited", "identical"):
            _require(type(obj[field]) is dict and set(obj[field]) == keys)
            _require(all(type(v) is bool for v in obj[field].values()))
        _require(type(obj["scores"]) is dict and set(obj["scores"]) == keys)
        values = score_values(validate_points(obj["points"]))
        _require(all(v is None or (type(v) is int and v in values) for v in obj["scores"].values()))
        labels = obj["descriptions"]
        _require(type(labels) is dict and set(labels) == {str(i) for i in values})
        _require(all(type(x) is str and x.strip() and len(x) <= 100 for x in labels.values()))
        obj["descriptions"] = {int(k): v for k, v in labels.items()}
        _require(type(obj["cursor"]) is int and 0 <= obj["cursor"] < len(keys))
        _require(type(obj["revision"]) is int and 0 <= obj["revision"] <= 2**53)
        _require(type(obj["updated"]) is str and datetime.fromisoformat(obj["updated"]).tzinfo is not None)
        if legacy:
            obj.update(comments=dict.fromkeys(obj["ids"], ""), content_version=obj["revision"],
                       timing="unavailable", elapsed_seconds=None)
        _require(type(obj["comments"]) is dict and set(obj["comments"]) == keys)
        _require(all(valid_comment(v) and (not v or obj["scores"][k] is not None)
                     for k, v in obj["comments"].items()))
        _require(type(obj["content_version"]) is int and
                 obj["revision"] <= obj["content_version"] <= 2**53)
        _require(obj["revision"] or not obj["content_version"])
        flags = obj.pop("flagged_ids")
        candidate = Review(**obj)
        _require(all(candidate.visited[k] or candidate.scores[k] is None for k in keys))
        _require(flags == candidate.flagged_ids)
        _require(candidate.completed <= candidate.revision)
        _require(bool(candidate.completed) == bool(candidate.revision))
        status, seconds = candidate.timing, candidate.elapsed_seconds
        _require(status in ("disabled", "unavailable", "waiting", "paused", "running", "complete"))
        if status in ("disabled", "unavailable", "waiting"):
            _require(seconds is None)
            if status == "waiting":
                _require(not any(candidate.visited.values()))
        else:
            _require(any(candidate.visited.values()))
            _require(type(seconds) in (int, float) and math.isfinite(seconds) and seconds >= 0)
            _require((status == "complete") == (candidate.completed == len(keys)))
            if status == "running":
                candidate.timing = "paused"
        _pack(obj)  # reject malformed Unicode before display
    except (ValueError, TypeError, KeyError, OverflowError, RecursionError, zlib.error):
        raise ValueError("Choose an intact GPC/4 or GPC/3 progress file. Earlier formats lack presentation records and cannot be imported.") from None
    if candidate.fingerprint != active.fingerprint or candidate.ids != active.ids:
        raise ValueError("This progress file needs the exact original workbook, including its row order.")
    if candidate.identical != active.identical:
        raise ValueError("The saved text comparison does not match this workbook.")
    old_defaults = default_descriptions(active.points)
    old_defaults[0] = "same or identical"
    compatible = (candidate.descriptions == active.descriptions or
                  (active.descriptions == default_descriptions(active.points)
                   and candidate.descriptions == old_defaults))
    if not admin and (candidate.points != active.points or not compatible):
        raise ValueError("The scale or labels differ. Ask the administrator to verify the settings and unlock this session.")
    return candidate

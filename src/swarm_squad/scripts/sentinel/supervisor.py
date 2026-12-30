"""
LLM supervisors for sentinel episodes.

Three agents each watch one cluster of vehicles. Every window an agent reads a
text summary of its cluster's telemetry plus all agents' messages from the
previous window, and answers with a JSON verdict. Supervision is open-loop:
verdicts are recorded, never fed back into the flight.
"""

import json
import urllib.request
from urllib.parse import urlparse

import numpy as np
import pandas as pd

NAMES = "ABC"
ACTIONS = ["hold", "reroute", "distrust"]
SCHEMA = {
    "type": "object",
    "properties": {
        "message": {"type": "string"},
        "flags": {"type": "array", "items": {"type": "integer"}},
        "confidence": {"type": "number"},
        "action": {"type": "string", "enum": ACTIONS},
    },
    "required": ["message", "flags", "confidence", "action"],
}
SYSTEM = """\
You are supervisor agent {name}, one of three LLM agents (A, B, C) overseeing a \
swarm of {n} UAVs flying in formation. You watch UAVs {ids}. Each UAV broadcasts \
its GNSS position; neighbours also measure their distance to it with UWB ranging, \
which GNSS attacks cannot touch.

Signs of trouble:
- GNSS spoofing: one UAV's GNSS/range residual grows steadily (its reported \
position disagrees with the ranges its neighbours measure), often with a velocity \
mismatch. Neighbours of a spoofed UAV see a raised max residual but a normal mean.
- Jamming: packet delivery collapses, latency jumps, RSSI gets noisy, GNSS jitter \
rises and fewer neighbours are heard. Jamming also inflates residuals, so low \
delivery points to jamming rather than spoofing.
Typical nominal values: residual mean about 1 m, delivery above 0.9, latency \
about 12 ms. Most UAVs are nominal most of the time: flag a UAV only when its \
numbers clearly stand out, and answer with flags [] and action "hold" when \
nothing does.

Every 2 s you get your UAVs' telemetry and the agents' previous messages. Reply \
in JSON:
- message: 1-3 sentences to the other agents, naming UAVs as "UAV <id>" and \
saying whether you suspect spoofing or jamming.
- flags: ids of UAVs (any cluster) you believe are compromised, [] if none.
- confidence: 0 to 1, how sure you are of your assessment.
- action: "hold" (keep formation), "reroute" (avoid a jammed area) or \
"distrust" (neighbours should ignore a flagged UAV's data)."""
LINE = (
    "UAV {vehicle}: residual mean {res_mean:.1f} m / max {res_max:.1f} m, "
    "formation error {form_err:.1f} m, velocity mismatch {vel_innov:.2f} m/s, "
    "GNSS jitter {gnss_jitter:.2f} m, delivery {pdr:.2f} ({n_nbrs:.1f} neighbours), "
    "latency {latency:.0f} ms, RSSI {rssi_mean:.0f} dBm (var {rssi_var:.0f}), "
    "control effort {effort:.1f} m/s2"
)


class Ollama:
    """Chat and embedding adapter for an Ollama server (0.5+ for JSON-schema output)."""

    def __init__(self, url, model, embed_model="nomic-embed-text", timeout=300):
        parsed = urlparse(url)
        if parsed.scheme not in ("http", "https") or not parsed.netloc:
            raise ValueError("Ollama URL must be an http or https address")
        self.url, self.model, self.embed_model = url.rstrip("/"), model, embed_model
        self.timeout = timeout

    def chat(self, system, user, seed):
        reply = self._post(
            "/api/chat",
            {
                "model": self.model,
                "messages": [
                    {"role": "system", "content": system},
                    {"role": "user", "content": user},
                ],
                "format": SCHEMA,
                "stream": False,
                "keep_alive": "30m",
                "options": {"temperature": 0.3, "seed": seed, "num_predict": 200},
            },
        )
        return json.loads(reply["message"]["content"])

    def embed(self, texts):
        reply = self._post("/api/embed", {"model": self.embed_model, "input": texts})
        return np.asarray(reply["embeddings"], dtype="float32")

    def _post(self, path, body):
        request = urllib.request.Request(
            self.url + path,
            data=json.dumps(body).encode(),
            headers={"Content-Type": "application/json"},
        )
        with urllib.request.urlopen(request, timeout=self.timeout) as response:
            return json.load(response)


def supervise(windows_ep, llm):
    """Run the agents over one episode's windows; one row per agent per window."""
    episode = int(windows_ep["episode"].iloc[0])
    n = windows_ep["vehicle"].nunique()
    rows, previous = [], []
    for w, win in windows_ep.sort_values(["window", "vehicle"]).groupby("window"):
        current = []
        for k, block in win.groupby("cluster"):
            system = SYSTEM.format(name=NAMES[k], n=n, ids=_ids(block["vehicle"]))
            user = _prompt(block, previous, k)
            try:
                verdict = _verdict(
                    llm.chat(system, user, seed=episode * 1000 + w * 10 + k), n
                )
            except (ValueError, TypeError):  # malformed or truncated JSON
                verdict = dict(
                    message="", flags=[], confidence=0.0, action="hold", ok=False
                )
            current.append(dict(window=int(w), agent=int(k), **verdict))
        rows += current
        previous = current
    messages = pd.DataFrame(rows)
    texts = [m or "(no message)" for m in messages["message"]]
    messages["emb"] = list(llm.embed(texts))
    messages.insert(0, "episode", episode)
    return messages


def _ids(vehicles):
    return ", ".join(str(v) for v in vehicles)


def _prompt(block, previous, agent):
    t_end = block["t_end"].iloc[0]
    lines = [f"t = {t_end:.0f} s. Your UAVs:"]
    lines += [LINE.format(**row) for row in block.to_dict("records")]
    lines.append("Previous messages:" if previous else "No messages yet.")
    for m in previous:
        who = "You" if m["agent"] == agent else f"Agent {NAMES[m['agent']]}"
        lines.append(
            f'{who} (flags {m["flags"]}, confidence {m["confidence"]:.2f}): "{m["message"]}"'
        )
    return "\n".join(lines)


def _verdict(raw, n):
    confidence = float(raw.get("confidence", 0))
    if 1 < confidence <= 100:  # answered in percent
        confidence /= 100
    flags = sorted({int(f) for f in raw.get("flags", []) if 1 <= int(f) <= n})
    action = raw.get("action")
    return dict(
        message=str(raw.get("message", "")).strip(),
        flags=flags,
        confidence=min(max(confidence, 0.0), 1.0),
        action=action if action in ACTIONS else "hold",
        ok=True,
    )

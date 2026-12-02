"""Scam analysis engine (no networking): privacy shield, image reading,
signal extraction, decision engine (scam meter) and fingerprints.

The LLM (if configured) only contributes *signals*; the percentage is always
computed here from config/decision.json, so every score is explainable."""

"""Shared controls for AI agent builds: one model contract, one approval gate, one audit log, one eval harness.

Import what is needed from the module that owns it, for example `from agentkit.model import BaselineClient`.
Nothing here imports the model SDK at import time.
"""

"""The order state machine. Allowed transitions come from config.yaml."""


class TransitionRefused(Exception):
    pass


class StateMachine:
    def __init__(self, cfg):
        self.states = list(cfg["states"])
        self.allowed = {s: set(t) for s, t in cfg["transitions"].items()}
        unknown = set(self.allowed) - set(self.states)
        for targets in self.allowed.values():
            unknown |= set(targets) - set(self.states)
        if unknown:
            raise ValueError("config names unknown states: " + ", ".join(sorted(unknown)))

    def can(self, a, b):
        return b in self.allowed.get(a, ())

    def check(self, a, b):
        if not self.can(a, b):
            raise TransitionRefused(f"{a} -> {b} is not allowed")

    def is_final(self, s):
        return not self.allowed.get(s)

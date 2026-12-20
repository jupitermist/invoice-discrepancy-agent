"""A scripted stand-in for the model client. Each script step is one model reply."""
from types import SimpleNamespace


def use(name: str, call_id: str = "t1", **args):
    return SimpleNamespace(type="tool_use", id=call_id, name=name, input=args)


def reply(*blocks, stop_reason: str = "tool_use"):
    return SimpleNamespace(stop_reason=stop_reason, content=list(blocks))


def text(words: str):
    return SimpleNamespace(type="text", text=words)


class FakeClient:
    def __init__(self, replies):
        self.replies = list(replies)
        self.requests = []
        self.messages = self

    def create(self, **kwargs):
        self.requests.append({**kwargs, "messages": list(kwargs["messages"])})
        item = self.replies.pop(0)
        if isinstance(item, Exception):
            raise item
        return item

"""Request-local reuse, never an agent-lifetime or cross-account cache."""

from contextvars import ContextVar
from functools import wraps
from inspect import signature

_data = ContextVar("chat_turn_data", default=None)


def turn_value(key, loader):
    cache = _data.get()
    if cache is None:
        return loader()
    if key not in cache:
        cache[key] = loader()
    return cache[key]


def invalidate_turn_value(key):
    cache = _data.get()
    if cache is not None:
        cache.pop(key, None)


def with_turn_data(function):
    @wraps(function)
    def wrapped(*args, **kwargs):
        token = _data.set({})
        try:
            return function(*args, **kwargs)
        finally:
            _data.reset(token)

    return wrapped


def with_turn_memory(function):
    parameters = signature(function)

    @wraps(function)
    def wrapped(self, *args, **kwargs):
        arguments = parameters.bind(self, *args, **kwargs).arguments
        member = not str(self.user_id).startswith("guest-")
        try:
            if member:
                self.memory.start_request(
                    arguments.get("request_id"),
                    history_snapshot=arguments.get("history_snapshot"),
                )
            return function(self, *args, **kwargs)
        finally:
            if member:
                self.memory.end_request()

    return wrapped


def in_turn():
    return _data.get() is not None

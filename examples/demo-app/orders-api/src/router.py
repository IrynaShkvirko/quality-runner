"""A tiny route table: `@router.get("/path")` registers a handler; `{name}` in a path is a parameter."""
import re


class Router:
    def __init__(self):
        self.routes = []

    def _add(self, method, path):
        pattern = re.compile("^" + re.sub(r"\{(\w+)\}", r"(?P<\1>[^/]+)", path) + "$")

        def register(fn):
            self.routes.append((method, pattern, fn))
            return fn
        return register

    def get(self, path):
        return self._add("GET", path)

    def patch(self, path):
        return self._add("PATCH", path)

    def match(self, method, path):
        for m, pattern, fn in self.routes:
            hit = pattern.match(path)
            if hit and m == method:
                return fn, hit.groupdict()
        return None, None


router = Router()

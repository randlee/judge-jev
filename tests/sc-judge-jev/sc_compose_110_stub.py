"""A deterministic stand-in for sc-compose 1.10's create/ScError API."""

from types import ModuleType, SimpleNamespace


def sc_compose_110(*, fail_at=None, rendered_text="<html/>\n"):
    module = ModuleType("sc_compose")
    calls = []

    class ScError:
        def __init__(self, code, message):
            self.code = code
            self.message = message

    def result(stage, value):
        calls.append(stage)
        if stage == fail_at:
            return ScError(f"ERR_{stage.upper()}", f"synthetic {stage} failure")
        return value

    class ComposeMode:
        @staticmethod
        def file(path):
            return result("mode", SimpleNamespace(path=path))

    class ComposePolicy:
        def __new__(cls, *args, **kwargs):
            raise AssertionError("sc-compose 1.10 policy requires create()")

        @classmethod
        def create(cls, *, strict_undeclared_variables=False):
            return result(
                "policy",
                SimpleNamespace(
                    strict_undeclared_variables=strict_undeclared_variables
                ),
            )

    class ComposeRequest:
        def __new__(cls, *args, **kwargs):
            raise AssertionError("sc-compose 1.10 request requires create()")

        @classmethod
        def create(cls, directory, mode, *, vars_input=None, policy=None):
            return result(
                "request",
                SimpleNamespace(
                    directory=directory,
                    mode=mode,
                    vars_input=vars_input,
                    policy=policy,
                ),
            )

    def compose_file(request):
        return result("compose", SimpleNamespace(rendered_text=rendered_text))

    module.ScError = ScError
    module.ComposeMode = ComposeMode
    module.ComposePolicy = ComposePolicy
    module.ComposeRequest = ComposeRequest
    module.compose_file = compose_file
    module.calls = calls
    return module

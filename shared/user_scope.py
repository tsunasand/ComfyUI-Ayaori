"""Current-user resolver shared by every HTTP route and node-execution path
that needs a validated per-user storage scope.

"Validated" means only that ComfyUI's UserManager confirmed the id is a
registered user for this request; it is not authentication or
authorization. Callers must never substitute a client-supplied user id or
fall back to another scope when resolution fails.
"""


class UserScopeError(Exception):
    """Blocking error: no safely validated user scope is available. Callers
    must stop before touching any user-scoped data (prompts, model
    families, settings) rather than falling back to another user or `default`."""

    def __init__(self, kind, detail=None):
        self.kind = kind
        self.detail = detail
        super().__init__(f"{kind}: {detail}" if detail else kind)


def resolve_http_user(request, user_manager=None):
    """Resolve the validated current user for an HTTP request context.
    `user_manager` is injectable for tests (a test double exposing
    `get_request_user_id(request)`); production callers omit it and get
    ComfyUI's real `PromptServer.instance.user_manager`.

    Never reads the user id from query, body, widget, or path values on
    `request` itself -- only the manager's own validated resolution is used.
    """
    if user_manager is None:
        from server import PromptServer  # local import: optional at test time
        user_manager = PromptServer.instance.user_manager
    try:
        return user_manager.get_request_user_id(request)
    except KeyError as exc:
        raise UserScopeError("unresolved_request_user", str(exc)) from exc


def resolve_node_execution_user(multi_user=None):
    """Resolve the user scope for workflow node execution (no HTTP request
    context is available inside a node). In single-user mode this returns
    ComfyUI's own contractual `default` -- not a fallback guess, but the
    value ComfyUI itself guarantees when `--multi-user` is not set. In
    multi-user mode there is no standard contract for propagating the
    requesting user into node execution, so this raises rather than
    inventing one via middleware or process-global state.
    """
    if multi_user is None:
        from comfy.cli_args import args  # local import: optional at test time
        multi_user = bool(getattr(args, "multi_user", False))
    if multi_user:
        raise UserScopeError("multi_user_node_execution_scope_unavailable")
    return "default"


def get_user_root(user_id, get_public_user_directory=None):
    """Resolve `<user-root>/ComfyUI_Ayaori` for a validated
    user id. `get_public_user_directory` is injectable for tests; production
    callers omit it and get `folder_paths.get_public_user_directory`.
    """
    if get_public_user_directory is None:
        import folder_paths
        get_public_user_directory = folder_paths.get_public_user_directory
    root = get_public_user_directory(user_id)
    if root is None:
        raise UserScopeError("invalid_user_scope", user_id)
    import os
    return os.path.join(root, "ComfyUI_Ayaori")

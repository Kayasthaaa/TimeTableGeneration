import threading


_thread_locals = threading.local()


def get_current_user():
    """Return the authenticated user stored for the current request thread."""
    return getattr(_thread_locals, 'user', None)


def get_current_ip_address():
    """Return the client IP address stored for the current request thread."""
    return getattr(_thread_locals, 'ip_address', None)


class AuditUserMiddleware:
    """
    Store request-specific user and IP details so model signals can write
    meaningful audit records without every save() call passing those values.
    """

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        # Keep the current user for downstream audit logging.
        _thread_locals.user = getattr(request, 'user', None)
        # Keep the remote IP address for traceability.
        _thread_locals.ip_address = request.META.get('REMOTE_ADDR')

        response = self.get_response(request)

        # Clear the thread-local data after the response has been produced.
        _thread_locals.user = None
        _thread_locals.ip_address = None
        return response

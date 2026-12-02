
class FPAError(Exception): pass
class FPAAuthenticationError(FPAError): pass
class FPARateLimitError(FPAError):
    def __init__(self,message="rate limited",*,retry_after_seconds=None):
        super().__init__(message); self.retry_after_seconds=retry_after_seconds
class FPAConnectionError(FPAError): pass
class FPATimeoutError(FPAConnectionError): pass
class FPAMalformedDataError(FPAError): pass
class FPAUnsupportedResponseError(FPAError): pass
class FPAProviderError(FPAError): pass

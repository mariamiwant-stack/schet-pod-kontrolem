# FILE: app/domain/errors.py
# PURPOSE: Ошибки домена.
# INPUT: нет
# OUTPUT: исключения
# DEPENDS: нет
# ACCEPTANCE: ошибки наследуются от Exception и несут код
# TODO-VERIFY: нет

class DomainError(Exception):
    code = "domain_error"


class MCPError(DomainError):
    code = "mcp_error"


class MatchAmbiguous(DomainError):
    code = "match_ambiguous"


class ConfigError(DomainError):
    code = "config_error"


class NotFoundError(DomainError):
    code = "not_found"


class LLMError(DomainError):
    code = "llm_error"
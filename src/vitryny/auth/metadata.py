"""Метадані сервера входу, RFC 8414: де вхід, де token, де реєстрація і що сервер приймає.

`client_id_metadata_document_supported` — програма може дати адресу свого документа (CIMD, `auth/cimd.py`);
`registration_endpoint` (DCR) лишається для старіших програм. `authorization_response_iss_parameter_supported` —
перехід із кодом несе `iss` = `issuer` (RFC 9207; MCP 2026-07-28, authorization): програма бачить, що код саме від нас.
"""

from vitryny.out.encode import Value
from vitryny.out.texts import Fixed
from vitryny.out.values import Flag, Link


def record() -> Value:
    """`issuer` — сама адреса BASE_URL; PKCE лише S256, програми без секрету (`none`)."""
    return {
        "issuer": Link(""),
        "authorization_endpoint": Link("/authorize"),
        "token_endpoint": Link("/token"),
        "registration_endpoint": Link("/register"),
        "response_types_supported": (Fixed("oauth.response_type.code"),),
        "grant_types_supported": (
            Fixed("oauth.grant_type.authorization_code"),
            Fixed("oauth.grant_type.refresh_token"),
        ),
        "code_challenge_methods_supported": (Fixed("oauth.pkce.s256"),),
        "token_endpoint_auth_methods_supported": (Fixed("oauth.auth_method.none"),),
        "client_id_metadata_document_supported": Flag(True),
        "authorization_response_iss_parameter_supported": Flag(True),
    }

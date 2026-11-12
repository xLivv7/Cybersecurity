"""One opaque identity for equivalent logins, including unknown accounts."""

from ipaddress import IPv6Address, ip_address

from django.utils.crypto import salted_hmac


def login_identity_key(login):
    return salted_hmac(
        "security.login-identity.v1", login.strip().casefold(), algorithm="sha256"
    ).hexdigest()


def ip_identity_key(address):
    if not isinstance(address, str) or "%" in address:
        raise ValueError("Nieprawidłowy adres klienta.")
    parsed = ip_address(address)
    if isinstance(parsed, IPv6Address) and parsed.ipv4_mapped is not None:
        parsed = parsed.ipv4_mapped
    return salted_hmac(
        "security.login-ip.v1", str(parsed), algorithm="sha256"
    ).hexdigest()


def request_ip_key(request):
    try:
        return ip_identity_key(request.META.get("REMOTE_ADDR"))
    except ValueError:
        return None

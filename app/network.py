"""Поиск локальных IPv4-адресов без обращения к внешним сервисам."""

from ipaddress import IPv4Address
import socket


def get_lan_ipv4_addresses() -> list[str]:
    try:
        entries = socket.getaddrinfo(
            socket.gethostname(), None, family=socket.AF_INET, type=socket.SOCK_STREAM
        )
    except OSError:
        return []

    addresses = set()
    for entry in entries:
        try:
            address = IPv4Address(entry[4][0])
        except (ValueError, IndexError):
            continue
        if not (
            address.is_loopback or address.is_link_local or address.is_unspecified
            or address.is_multicast or address.is_reserved
        ):
            addresses.add(address)
    return [str(address) for address in sorted(addresses)]

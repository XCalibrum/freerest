"""Składanie zależności i portów między modułami."""

import modules.connectors as connectors
import modules.credentials as credentials
import modules.events as events
import modules.livelog as livelog
import modules.objects as objects
import modules.packages as packages
import modules.queues as queues
import modules.systems as systems


def configure_wiring() -> None:
    """Podpina realizacje portów między modułami (działa także w testach aplikacji)."""
    objects.set_provisioner(systems.ObjectCrudProvisioner())
    # kto używa poświadczenia: łączniki (R20)
    credentials.set_usage_checks([connectors.credential_usage])
    # wejście łączników z tematów i kolejek (D37)
    events.add_publish_listener(connectors.on_event)
    queues.add_publish_listener(connectors.on_message)
    # strumień na żywo (R21): wszystkie publikacje na tematy i kolejki
    events.add_publish_listener(livelog.on_event)
    queues.add_publish_listener(livelog.on_message)
    livelog.install()  # zdarzenia brokerów (połączenia, metody protokołu, błędy)
    # łączniki w paczkach (klucz `connectors`)
    packages.set_connector_packager(connectors.Packager())

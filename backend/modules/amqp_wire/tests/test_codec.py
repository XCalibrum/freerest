"""Kodek AMQP bez sieci: metody z polami bitowymi, tablice pól, nagłówek treści, ramki."""

from modules.amqp_wire.codec import (
    Buf,
    decode_header,
    decode_method,
    encode_header,
    encode_method,
    frame,
    read_table,
    write_table,
)


def test_metoda_z_bitami_w_obie_strony() -> None:
    raw = encode_method(
        "queue.declare",
        queue="q",
        durable=True,
        exclusive=False,
        auto_delete=True,
        arguments={"x-max-length": 5},
    )
    name, args = decode_method(raw)
    assert name == "queue.declare"
    assert (args["queue"], args["durable"], args["exclusive"], args["auto_delete"]) == (
        "q",
        True,
        False,
        True,
    )
    assert args["arguments"] == {"x-max-length": 5}


def test_tablica_z_zagniezdzeniem() -> None:
    table = {
        "s": "tekst",
        "i": 7,
        "big": 2**40,
        "b": True,
        "lista": [1, "a", {"k": "v"}],
        "nic": None,
    }
    assert read_table(Buf(write_table(table))) == table


def test_naglowek_tresci() -> None:
    props = {
        "content_type": "application/json",
        "headers": {"x-death": [{"count": 1}]},
        "priority": 3,
        "message_id": "m",
    }
    size, back = decode_header(encode_header(42, props))
    assert size == 42 and back == props


def test_ramka_ma_znacznik_konca() -> None:
    assert frame(8, 0, b"")[-1] == 0xCE

"""Unit tests for ``app.services.email_send``.

Exercises the SMTP backend over a mocked ``smtplib.SMTP`` /
``smtplib.SMTP_SSL`` (no real network), the typed-stub Graph
backend's ``NotImplementedError``, and the ``transport_for``
factory's dispatch.
"""

from __future__ import annotations

import smtplib
from unittest.mock import MagicMock, patch

import pytest

from app.services.email_send import (
    EmailMessage,
    GraphEmailTransport,
    SmtpEmailTransport,
    transport_for,
)
from app.services.operator_settings import EmailSettings


def _settings(*, encryption: str = "starttls") -> EmailSettings:
    return EmailSettings(
        transport="smtp",
        host="smtp.office365.com",
        port=587 if encryption == "starttls" else 465,
        username="alice@example.edu",
        password="app-pw-1234",
        from_display_name="Alice's Reviews",
        encryption=encryption,
    )


def _msg(*, cc: list[str] | None = None, bcc: list[str] | None = None) -> EmailMessage:
    return EmailMessage(
        from_addr="alice@example.edu",
        from_display_name="Alice's Reviews",
        to="rae@example.edu",
        subject="Invitation",
        body="Hello Rae.",
        cc=cc or [],
        bcc=bcc or [],
    )


# ── transport_for factory ────────────────────────────────────────────────


def test_transport_for_returns_smtp_backend() -> None:
    transport = transport_for(_settings())
    assert isinstance(transport, SmtpEmailTransport)


def test_transport_for_unknown_value_raises() -> None:
    bad = EmailSettings(
        transport="rot13",  # pyright: ignore[reportArgumentType]  -- an unknown transport, to prove refusal
        host="x",
        port=1,
        username="x",
        password="x",
        from_display_name=None,
        encryption="starttls",
    )
    with pytest.raises(ValueError, match="unknown transport"):
        transport_for(bad)


def test_smtp_backend_rejects_non_smtp_settings() -> None:
    bad = EmailSettings(
        transport="graph",  # pyright: ignore[reportArgumentType]  -- a non-SMTP transport, to prove refusal
        host="x",
        port=1,
        username="x",
        password="x",
        from_display_name=None,
        encryption="starttls",
    )
    with pytest.raises(ValueError, match="settings.transport='smtp'"):
        SmtpEmailTransport(bad)


# ── SMTP backend success paths ───────────────────────────────────────────


def test_smtp_send_starttls_happy_path() -> None:
    transport = SmtpEmailTransport(_settings())
    fake_smtp = MagicMock()
    with patch("smtplib.SMTP") as smtp_cls:
        smtp_cls.return_value.__enter__.return_value = fake_smtp
        # The transport uses ``with smtp`` via the ``_connect`` helper;
        # patching the constructor's instance directly is cleaner since
        # the helper returns the (logged-in) connection. Patch the
        # private helper instead so we keep the test focused on the
        # outer send flow.
        with patch.object(transport, "_connect") as connect:
            connect.return_value.__enter__.return_value = fake_smtp
            connect.return_value.__exit__.return_value = False
            result = transport.send(_msg())
    assert result.ok is True
    assert result.error_message is None
    fake_smtp.send_message.assert_called_once()
    kwargs = fake_smtp.send_message.call_args.kwargs
    assert kwargs["from_addr"] == "alice@example.edu"
    assert kwargs["to_addrs"] == ["rae@example.edu"]


def test_smtp_send_includes_cc_and_bcc_recipients() -> None:
    transport = SmtpEmailTransport(_settings())
    fake_smtp = MagicMock()
    with patch.object(transport, "_connect") as connect:
        connect.return_value.__enter__.return_value = fake_smtp
        connect.return_value.__exit__.return_value = False
        transport.send(_msg(cc=["cc@x.edu"], bcc=["bcc@x.edu"]))
    kwargs = fake_smtp.send_message.call_args.kwargs
    assert kwargs["to_addrs"] == ["rae@example.edu", "cc@x.edu", "bcc@x.edu"]


def test_smtp_send_uses_implicit_ssl_when_encryption_is_ssl() -> None:
    """``encryption='ssl'`` ⇒ ``SMTP_SSL`` (port 465 style); ``starttls``
    is the implicit alternative — covered by the happy-path test."""
    transport = SmtpEmailTransport(_settings(encryption="ssl"))
    with patch("smtplib.SMTP_SSL") as ssl_cls, patch("smtplib.SMTP") as plain_cls:
        plain_cls.return_value = MagicMock()
        ssl_cls.return_value = MagicMock()
        transport._connect()
    ssl_cls.assert_called_once_with("smtp.office365.com", 465, timeout=30)
    plain_cls.assert_not_called()


def test_smtp_send_uses_starttls_when_encryption_is_starttls() -> None:
    transport = SmtpEmailTransport(_settings(encryption="starttls"))
    with patch("smtplib.SMTP") as plain_cls, patch("smtplib.SMTP_SSL") as ssl_cls:
        plain_cls.return_value = MagicMock()
        ssl_cls.return_value = MagicMock()
        transport._connect()
    plain_cls.assert_called_once_with("smtp.office365.com", 587, timeout=30)
    ssl_cls.assert_not_called()
    # ``starttls()`` and ``login()`` invoked on the SMTP instance.
    smtp_instance = plain_cls.return_value
    smtp_instance.starttls.assert_called_once()
    smtp_instance.login.assert_called_once_with("alice@example.edu", "app-pw-1234")


def test_from_header_quotes_a_display_name_with_specials() -> None:
    """The From display name goes through ``formataddr``: a comma or a
    quote in it is quoted rather than read as a second address
    (findings O10)."""
    from dataclasses import replace
    from email.utils import getaddresses

    from app.services.email_send import _build_message

    settings = replace(_settings(), from_display_name='Doe, Jane "JD"')
    payload = _build_message(_msg(), settings)
    [(name, addr)] = getaddresses([str(payload["From"])])
    assert (name, addr) == ('Doe, Jane "JD"', "alice@example.edu")


@pytest.mark.parametrize(
    "field, value",
    [
        ("subject", "Invitation\r\nBcc: evil@x.edu"),
        ("subject", "Invitation\nX-Injected: 1"),
        ("to", "rae@example.edu\r\nRCPT TO:<evil@x.edu>"),
        ("cc", ["cc@x.edu\nBcc: evil@x.edu"]),
        ("bcc", ["bcc@x.edu\r\nRCPT TO:<evil@x.edu>"]),
        ("reply_to", "help@x.edu\nBcc: evil@x.edu"),
    ],
)
def test_smtp_send_refuses_a_line_break_in_a_header_or_recipient(field: str, value: object) -> None:
    """A CR or LF in the subject, a recipient or Cc / Bcc is refused as a
    failed ``SendResult`` before anything connects — never raised, and
    Bcc, which the stdlib never sees as a header, included (findings
    O10)."""
    from dataclasses import replace

    transport = SmtpEmailTransport(_settings())
    with patch.object(transport, "_connect") as connect:
        result = transport.send(replace(_msg(), **{field: value}))
    assert result.ok is False
    assert result.error_message is not None
    assert "line break" in result.error_message
    connect.assert_not_called()


@pytest.mark.parametrize(
    "setting, value",
    [
        ("username", "alice@example.edu\nRCPT TO:<evil@x.edu>"),
        ("from_display_name", "Alice\r\nBcc: evil@x.edu"),
    ],
)
def test_smtp_send_refuses_a_line_break_in_the_operator_settings(setting: str, value: str) -> None:
    """The envelope sender is the SMTP username and the From name the
    display name, both from the operator's settings: a line break in
    either is refused the same way (findings O10, the read of #3111)."""
    from dataclasses import replace

    transport = SmtpEmailTransport(replace(_settings(), **{setting: value}))
    with patch.object(transport, "_connect") as connect:
        result = transport.send(_msg())
    assert result.ok is False
    assert "line break" in (result.error_message or "")
    connect.assert_not_called()


# ── SMTP backend failure paths ───────────────────────────────────────────


def test_smtp_auth_error_returns_failed_send_result() -> None:
    transport = SmtpEmailTransport(_settings())
    with patch.object(transport, "_connect") as connect:
        connect.side_effect = smtplib.SMTPAuthenticationError(
            535, b"5.7.3 Authentication unsuccessful"
        )
        result = transport.send(_msg())
    assert result.ok is False
    assert "Authentication failed" in (result.error_message or "")
    assert result.transport_response is not None


def test_smtp_connection_error_returns_failed_send_result() -> None:
    transport = SmtpEmailTransport(_settings())
    with patch.object(transport, "_connect") as connect:
        connect.side_effect = smtplib.SMTPConnectError(421, b"4.4.1 Service not available")
        result = transport.send(_msg())
    assert result.ok is False
    assert "Couldn't connect" in (result.error_message or "")


def test_smtp_recipients_refused_returns_failed_send_result() -> None:
    transport = SmtpEmailTransport(_settings())
    with patch.object(transport, "_connect") as connect:
        fake_smtp = MagicMock()
        fake_smtp.send_message.side_effect = smtplib.SMTPRecipientsRefused(
            {"rae@example.edu": (550, b"5.1.1 user unknown")}
        )
        connect.return_value.__enter__.return_value = fake_smtp
        connect.return_value.__exit__.return_value = False
        result = transport.send(_msg())
    assert result.ok is False
    assert "refused one or more recipients" in (result.error_message or "")


def test_smtp_oserror_during_connect_returns_failed_send_result() -> None:
    """Network blip / DNS failure surfaces as ``OSError``; the backend
    catches it and returns a failed ``SendResult`` rather than letting
    the exception bubble into the dispatcher."""
    transport = SmtpEmailTransport(_settings())
    with patch.object(transport, "_connect") as connect:
        connect.side_effect = OSError("name or service not known")
        result = transport.send(_msg())
    assert result.ok is False
    assert "SMTP send failed" in (result.error_message or "")


# ── Graph transport (14F rung 2) ─────────────────────────────────────────


def test_graph_transport_sends_through_the_mailer() -> None:
    from cordware.graph import FakeMailer

    mailer = FakeMailer()
    result = GraphEmailTransport(mailer).send(_msg())
    assert result.ok
    [sent] = mailer.sent
    assert (sent.to, sent.save_to_sent_items) == (_msg().to, False)


@pytest.mark.parametrize("kind", ["no_token", "unauthorized", "forbidden", "network"])
def test_graph_transport_turns_a_graph_error_into_a_failed_result(kind: str) -> None:
    from cordware.graph import GraphError, MailMessage

    class Refusing:
        def send_mail(self, message: MailMessage) -> None:
            raise GraphError(kind)

    result = GraphEmailTransport(Refusing()).send(_msg())
    assert not result.ok
    assert result.error_message
    assert result.transport_response == kind


def test_reply_to_reaches_the_smtp_message() -> None:
    """Findings D8: the SMTP transport sets Reply-To, as the Graph one
    does; without one there is no header."""
    from dataclasses import replace

    from app.services.email_send import _build_message

    assert _build_message(_msg(), _settings())["Reply-To"] is None
    payload = _build_message(replace(_msg(), reply_to="help@example.edu"), _settings())
    assert payload["Reply-To"] == "help@example.edu"


# --- 14G Item 2 rung 2: as the notifications mailbox --------------------------


def test_the_app_mail_transport_sends_as_the_mailbox_with_the_reply_to() -> None:
    from app.services.email_send import AppMailTransport
    from cordware.app_mail import FakeAppMailer

    sender = FakeAppMailer(mailbox="notifications@example.edu")
    transport = AppMailTransport(sender)
    msg = EmailMessage(
        from_addr="ignored@example.edu",
        from_display_name="Ignored",
        to="reviewer@example.edu",
        subject="You are invited",
        body="Your link",
        cc=["cc@example.edu"],
        bcc=["bcc@example.edu"],
        reply_to="operator@example.edu",
        save_to_sent_items=True,
    )
    result = transport.send(msg)
    assert result.ok
    assert transport.backend == "app_mail" and transport.mailbox == "notifications@example.edu"
    [sent] = sender.sent
    assert sent.to == ("reviewer@example.edu",)
    assert (sent.subject, sent.body) == ("You are invited", "Your link")
    assert sent.cc == ("cc@example.edu",) and sent.bcc == ("bcc@example.edu",)
    assert sent.reply_to == "operator@example.edu"


@pytest.mark.parametrize(
    ("kind", "fragment"),
    [
        ("not_configured", "not set up"),
        ("forbidden", "notifications mailbox"),
        ("throttled", "was not sent"),
        ("server", "may or may not have gone"),
    ],
)
def test_the_app_mail_transport_reports_a_refusal_without_raising(kind: str, fragment: str) -> None:
    from app.services.email_send import AppMailTransport
    from cordware.app_mail import AppMailError, AppMessage, AppReceipt

    class Refusing:
        mailbox = "notifications@example.edu"

        def send_mail(self, message: AppMessage) -> AppReceipt:
            raise AppMailError(kind, step="send", status=403)

    result = AppMailTransport(Refusing()).send(_msg())
    assert not result.ok
    assert result.failure_kind == kind
    assert result.error_message is not None and fragment in result.error_message
    assert result.transport_response is not None and result.transport_response.startswith(kind)

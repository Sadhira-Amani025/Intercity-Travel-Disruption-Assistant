import html
import logging
import smtplib
import ssl
from email.message import EmailMessage

from app.config import get_settings

logger = logging.getLogger(__name__)


class SmtpConfigurationError(RuntimeError):
    """Raised when required SMTP server credentials are missing."""


class SmtpDeliveryError(RuntimeError):
    """Raised when the SMTP server rejects authentication or message delivery."""


def is_smtp_configured() -> bool:
    """Return True when minimum SMTP credentials are configured."""
    settings = get_settings()
    return bool(
        settings.SMTP_HOST.strip()
        and settings.SMTP_USER.strip()
        and settings.SMTP_PASSWORD.strip()
    )


def send_email(
    recipient_email: str,
    subject: str,
    text_body: str,
    html_body: str | None = None,
) -> None:
    """Send an email via configured SMTP server using STARTTLS or SSL."""
    settings = get_settings()
    host = settings.SMTP_HOST.strip()
    user = settings.SMTP_USER.strip()
    password = settings.SMTP_PASSWORD.strip()
    if "gmail.com" in host.lower():
        compact = "".join(password.split())
        if len(compact) == 16:
            password = compact

    if not host or not user or not password:
        raise SmtpConfigurationError(
            "SMTP email service is not configured. Set SMTP_HOST, SMTP_USER, and SMTP_PASSWORD in backend/.env."
        )

    from_addr = settings.SMTP_FROM_EMAIL.strip() or user
    from_name = settings.SMTP_FROM_NAME.strip() or "TravelAssist Support"

    message = EmailMessage()
    message["Subject"] = subject
    message["From"] = f"{from_name} <{from_addr}>"
    message["To"] = recipient_email
    message.set_content(text_body)
    if html_body:
        message.add_alternative(html_body, subtype="html")

    context = ssl.create_default_context()
    try:
        if settings.SMTP_USE_SSL:
            with smtplib.SMTP_SSL(host, settings.SMTP_PORT, timeout=15, context=context) as server:
                server.ehlo()
                server.login(user, password)
                server.send_message(message)
        else:
            with smtplib.SMTP(host, settings.SMTP_PORT, timeout=15) as server:
                server.ehlo()
                if settings.SMTP_USE_TLS:
                    server.starttls(context=context)
                    server.ehlo()
                server.login(user, password)
                server.send_message(message)
    except smtplib.SMTPAuthenticationError as exc:
        logger.warning("SMTP authentication failed for host=%s user=%s", host, user)
        raise SmtpDeliveryError(
            "SMTP authentication failed. Check SMTP_USER and SMTP_PASSWORD (use a Gmail App Password for Gmail)."
        ) from exc
    except (smtplib.SMTPException, OSError) as exc:
        logger.warning("SMTP delivery error to %s via %s:%s: %s", recipient_email, host, settings.SMTP_PORT, exc)
        raise SmtpDeliveryError(f"Unable to deliver email via SMTP ({host}:{settings.SMTP_PORT}).") from exc


def send_password_reset_otp_email(
    recipient_email: str,
    recipient_name: str,
    otp_code: str,
    expire_minutes: int,
) -> None:
    """Send a 6-digit password reset OTP email to a registered traveler."""
    safe_name = html.escape(recipient_name or "Traveler")
    safe_code = html.escape(otp_code)
    subject = f"TravelAssist Password Reset OTP: {otp_code}"

    text_body = (
        f"Hello {recipient_name or 'Traveler'},\n\n"
        f"We received a request to reset your TravelAssist password.\n"
        f"Your 6-digit One-Time Password (OTP) is: {otp_code}\n\n"
        f"This code expires in {expire_minutes} minutes and can only be used once.\n"
        f"If you did not request a password reset, you can safely ignore this email.\n\n"
        f"— TravelAssist Security"
    )

    html_body = f"""
    <div style="font-family: 'Segoe UI', Arial, sans-serif; max-width: 520px; margin: 0 auto; padding: 24px; background: #f7f9fc; color: #142b4a;">
      <div style="background: #ffffff; border: 1px solid #dbe6f5; border-radius: 14px; padding: 28px;">
        <div style="font-size: 13px; font-weight: 700; color: #2563eb; text-transform: uppercase; letter-spacing: 0.06em;">
          TravelAssist Security
        </div>
        <h2 style="margin: 8px 0 12px; color: #142b4a; font-size: 20px;">Password Reset Verification Code</h2>
        <p style="margin: 0 0 16px; color: #42546d; font-size: 14px; line-height: 1.6;">
          Hello {safe_name},<br />
          Use the following 6-digit OTP to verify your identity and reset your TravelAssist password:
        </p>
        <div style="background: #eff6ff; border: 1px dashed #2563eb; border-radius: 10px; padding: 16px; text-align: center; margin: 18px 0;">
          <span style="font-size: 30px; font-weight: 800; letter-spacing: 8px; color: #142b4a;">{safe_code}</span>
        </div>
        <p style="margin: 0 0 10px; color: #42546d; font-size: 13px;">
          This code expires in <strong>{expire_minutes} minutes</strong> and can only be used once.
        </p>
        <p style="margin: 0; color: #64748b; font-size: 12px;">
          If you did not request this password reset, you may safely ignore this email.
        </p>
      </div>
    </div>
    """

    send_email(
        recipient_email=recipient_email,
        subject=subject,
        text_body=text_body,
        html_body=html_body,
    )

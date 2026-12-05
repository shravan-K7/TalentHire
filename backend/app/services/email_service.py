"""
Centralized reusable email service for TalentHire using Django's SMTP backend.
- Never hardcodes or logs SMTP credentials.
- Email failures are caught, logged safely, and never break booking/payment workflows.
"""

import logging
import os
import smtplib
from typing import Iterable, Optional, Tuple, Union

from django.conf import settings
from django.core.mail import EmailMultiAlternatives, mailers
from django.template.loader import render_to_string

logger = logging.getLogger(__name__)


def _normalize_recipients(recipient_list: Union[str, Iterable[str]]) -> list[str]:
    if isinstance(recipient_list, str):
        return [recipient_list.strip()] if recipient_list.strip() else []
    return [str(r).strip() for r in (recipient_list or []) if str(r).strip()]


def send_email(
    subject: str,
    recipient_list: Union[str, Iterable[str]],
    message: str,
    html_message: Optional[str] = None,
    from_email: Optional[str] = None,
    fail_silently: bool = True,
) -> Tuple[bool, Optional[str]]:
    """
    Sends an email with plain-text body and optional HTML alternative.
    Returns (success: bool, error_message: str | None).
    """
    recipients = _normalize_recipients(recipient_list)
    if not recipients:
        msg = "No valid email recipients provided."
        logger.warning("Email skipped: %s", msg)
        return False, msg

    default_mailer = getattr(settings, "MAILERS", {}).get("default", {})
    options = default_mailer.get("OPTIONS", {})
    backend = default_mailer.get("BACKEND", "")
    host_user = options.get("username", "")
    host_pass = options.get("password", "")

    if backend == "django.core.mail.backends.smtp.EmailBackend":
        if not host_user or not host_pass:
            msg = "SMTP credentials (EMAIL_HOST_USER / EMAIL_HOST_PASSWORD) are not configured."
            logger.warning("Email skipped: %s", msg)
            return False, msg

    sender = from_email or getattr(settings, "DEFAULT_FROM_EMAIL", "") or host_user
    try:
        email = EmailMultiAlternatives(
            subject=subject,
            body=message,
            from_email=sender,
            to=recipients,
        )
        if html_message:
            email.attach_alternative(html_message, "text/html")

        sent_count = email.send(fail_silently=False)
        if sent_count > 0:
            return True, None
        return False, "Email backend reported 0 messages sent."
    except smtplib.SMTPAuthenticationError:
        err = "SMTP authentication failed. Verify EMAIL_HOST_USER and Gmail App Password."
        logger.error("Email delivery error (recipients=%s): %s", len(recipients), err)
        if not fail_silently:
            raise
        return False, err
    except smtplib.SMTPException as exc:
        err = f"SMTP error while sending email: {type(exc).__name__}"
        logger.error("Email delivery error (recipients=%s): %s", len(recipients), err)
        if not fail_silently:
            raise
        return False, err
    except Exception as exc:
        err = f"Unexpected error while sending email: {type(exc).__name__}"
        logger.exception("Email delivery error (recipients=%s): %s", len(recipients), err)
        if not fail_silently:
            raise
        return False, err


def verify_smtp_connection() -> Tuple[bool, str]:
    """
    Verifies SMTP server connectivity and authentication without sending an email
    using Django 6.1's mailers['default'].
    Returns (ok: bool, message: str).
    """
    default_mailer = getattr(settings, "MAILERS", {}).get("default", {})
    options = default_mailer.get("OPTIONS", {})
    host_user = options.get("username", "")
    host_pass = options.get("password", "")
    if not host_user or not host_pass:
        return False, "SMTP credentials (EMAIL_HOST_USER / EMAIL_HOST_PASSWORD) are not configured."

    conn = mailers["default"]
    try:
        conn.open()
        return True, "SMTP connection and authentication succeeded."
    except smtplib.SMTPAuthenticationError:
        return False, "SMTP authentication failed. Verify EMAIL_HOST_USER and Gmail App Password."
    except Exception as exc:
        return False, f"SMTP connection failed: {type(exc).__name__}"
    finally:
        try:
            conn.close()
        except Exception:
            pass


def _get_frontend_url() -> str:
    env_url = os.getenv("FRONTEND_URL", "").strip()
    if env_url:
        return env_url.rstrip("/")
    origins = getattr(settings, "CSRF_TRUSTED_ORIGINS", [])
    if origins:
        return str(origins[0]).rstrip("/")
    return "http://localhost:5173"


def send_welcome_email(user, role: str) -> Tuple[bool, Optional[str]]:
    """
    Sends a role-specific welcome email ('customer' or 'artist') after registration.
    Uses send_email() and never raises on failure.
    """
    if not user or not getattr(user, "email", None):
        return False, "User has no email address."

    role_norm = str(role or "").strip().lower()
    if role_norm not in ("customer", "artist"):
        return False, f"Unsupported role for welcome email: {role_norm}"

    display_name = (user.get_full_name() or user.username or "there").strip()
    frontend_url = _get_frontend_url()

    if role_norm == "artist":
        template_name = "emails/welcome_artist.html"
        subject = "Welcome to TalentHire — Set Up Your Artist Studio"
        cta_url = f"{frontend_url}/profile"
        plain_body = (
            f"Welcome to TalentHire, {display_name}!\n\n"
            "We're excited to welcome you to TalentHire as a Performing Artist.\n"
            "Complete your artist profile, set your service locations, and upload your portfolio "
            "to start receiving booking requests.\n\n"
            f"Go to Artist Dashboard: {cta_url}\n"
        )
    else:
        template_name = "emails/welcome_customer.html"
        subject = "Welcome to TalentHire — Discover & Book Performing Artists"
        cta_url = f"{frontend_url}/artists"
        plain_body = (
            f"Welcome to TalentHire, {display_name}!\n\n"
            "We're thrilled to have you join TalentHire as a customer.\n"
            "Discover verified performing artists and collaboration teams, check availability, "
            "and book talent securely for your upcoming events.\n\n"
            f"Explore Artists: {cta_url}\n"
        )

    try:
        html_body = render_to_string(
            template_name,
            {
                "display_name": display_name,
                "frontend_url": frontend_url,
                "cta_url": cta_url,
            },
        )
    except Exception as exc:
        logger.exception("Failed to render welcome email template %s: %s", template_name, type(exc).__name__)
        html_body = None

    return send_email(
        subject=subject,
        recipient_list=[user.email],
        message=plain_body,
        html_message=html_body,
        fail_silently=True,
    )


def send_contact_acknowledgement_email(contact_msg) -> Tuple[bool, Optional[str]]:
    """Send an acknowledgement email to the Contact Us submitter with their reference number."""
    subject = f"TalentHire Enquiry Received [{contact_msg.reference_number}]"
    plain_body = (
        f"Hi {contact_msg.full_name},\n\n"
        "Thank you for contacting TalentHire. We have received your enquiry and our team will review it shortly.\n\n"
        f"Reference Number: {contact_msg.reference_number}\n"
        f"Category: {contact_msg.get_category_display()}\n"
        f"Status: {contact_msg.get_status_display()}\n\n"
        "Your Message:\n"
        f"{contact_msg.message}\n\n"
        "Please keep your reference number for future correspondence.\n"
        "— TalentHire Support"
    )
    return send_email(
        subject=subject,
        recipient_list=[contact_msg.email],
        message=plain_body,
        fail_silently=True,
    )


def send_contact_admin_notification_email(contact_msg) -> Tuple[bool, Optional[str]]:
    """Notify configured admin/support email about a new Contact Us submission."""
    admin_email = (
        getattr(settings, "TALENTHIRE_ADMIN_NOTIFICATION_EMAIL", "")
        or getattr(settings, "TALENTHIRE_SUPPORT_EMAIL", "")
    )
    if not admin_email:
        return False, "No admin notification email configured."

    subject = f"[Contact Us] {contact_msg.get_category_display()} ({contact_msg.reference_number})"
    plain_body = (
        "A new Contact Us enquiry has been submitted on TalentHire.\n\n"
        f"Reference Number: {contact_msg.reference_number}\n"
        f"From: {contact_msg.full_name} <{contact_msg.email}>\n"
        f"Category: {contact_msg.get_category_display()}\n\n"
        "Message:\n"
        f"{contact_msg.message}\n"
    )
    return send_email(
        subject=subject,
        recipient_list=[admin_email],
        message=plain_body,
        fail_silently=True,
    )


def send_contact_admin_response_email(contact_msg) -> Tuple[bool, Optional[str]]:
    """Send an administrator's response to the Contact Us submitter."""
    subject = f"Re: TalentHire Enquiry [{contact_msg.reference_number}]"
    plain_body = (
        f"Hi {contact_msg.full_name},\n\n"
        f"Here is an update from TalentHire Support regarding your enquiry ({contact_msg.reference_number}):\n\n"
        f"{contact_msg.admin_response}\n\n"
        f"Current Status: {contact_msg.get_status_display()}\n"
        "— TalentHire Support"
    )
    return send_email(
        subject=subject,
        recipient_list=[contact_msg.email],
        message=plain_body,
        fail_silently=True,
    )

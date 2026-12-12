"""Owner-only enrollment. Run in a private interactive terminal, never capture output."""

from __future__ import annotations

import base64
import getpass
import os
import secrets
import sys
from datetime import UTC, datetime
from urllib.parse import quote
from uuid import UUID

from sqlalchemy import select

from finagent.core.config import get_settings
from finagent.database.models import PasswordCredential, Principal, Tenant, TotpFactor
from finagent.database.session import session_factory, transaction
from finagent.security.authentication import totp
from finagent.services.audit_service import writer as audit


def _show_private_qr(uri: str) -> None:
    """Show the enrollment secret only in a temporary local window, never in terminal output."""
    import tkinter as tk

    import qrcode  # type: ignore[import-untyped]  # Upstream package has no type information.

    qr = qrcode.QRCode(border=4)
    qr.add_data(uri)
    qr.make(fit=True)
    matrix = qr.get_matrix()
    scale = 7
    window = tk.Tk()
    window.title("FinAgent private authenticator setup")
    tk.Label(window, text="Scan with your authenticator app. Do not share this window.").pack(padx=12, pady=8)
    canvas = tk.Canvas(
        window, width=len(matrix) * scale, height=len(matrix) * scale, bg="white", highlightthickness=0
    )
    canvas.pack(padx=12)
    for y, row in enumerate(matrix):
        for x, dark in enumerate(row):
            if dark:
                canvas.create_rectangle(
                    x * scale, y * scale, (x + 1) * scale, (y + 1) * scale, fill="black", outline="black"
                )
    tk.Button(window, text="I have scanned the code", command=window.destroy).pack(pady=10)
    window.mainloop()


def main(operation: str = "enroll") -> None:
    settings = get_settings()
    totp.require_enabled(settings)
    url = os.environ.get("FINAGENT_MIGRATION_DATABASE_URL")
    if not url:
        raise SystemExit("Owner configuration required")
    principal_id = UUID(input("Existing human principal ID: ").strip())
    factory = session_factory(url)
    if operation == "revoke":
        reason = input("Reason for revocation: ").strip()
        if len(reason) < 10 or len(reason) > 200:
            raise SystemExit("A reason of 10 to 200 characters is required")
        if input("Type REVOKE to disable the existing authenticator: ").strip() != "REVOKE":
            raise SystemExit("Cancelled; no change made")
        with transaction(factory) as session:
            principal = session.scalar(
                select(Principal).where(Principal.id == principal_id).with_for_update()
            )
            tenant = session.get(Tenant, principal.tenant_id) if principal else None
            credential = session.scalar(
                select(PasswordCredential).where(PasswordCredential.principal_id == principal_id)
            )
            if (
                principal is None
                or principal.kind != "USER"
                or tenant is None
                or not tenant.is_synthetic
                or credential is None
            ):
                raise SystemExit("Synthetic human account required")
            factor = totp.factor_for(session, credential, lock=True)
            if factor is None or not factor.enabled:
                raise SystemExit("No active authenticator; no change made")
            factor.enabled = False
            factor.version += 1
            audit.record(
                session,
                tenant_id=tenant.id,
                action="totp_revoked",
                object_type="totp_factor",
                object_id=str(factor.id),
                outcome="SUCCESS",
                actor_principal_id=None,
                actor_kind="SYSTEM",
                details={"reason": reason},
            )
        print("AUTHENTICATOR_REVOKED; SESSION_GRANTS_INVALIDATED")
        return
    if operation != "enroll":
        raise SystemExit("Unsupported operation")
    # Check before showing a secret; never silently replace an enrolled authenticator.
    with transaction(factory) as session:
        principal = session.get(Principal, principal_id)
        if principal is None or principal.kind != "USER" or principal.status != "ACTIVE":
            raise SystemExit("Active human principal required")
        tenant = session.get(Tenant, principal.tenant_id)
        credential = session.scalar(
            select(PasswordCredential).where(PasswordCredential.principal_id == principal.id)
        )
        if (
            tenant is None
            or not tenant.is_synthetic
            or tenant.status != "ACTIVE"
            or credential is None
            or not credential.enabled
        ):
            raise SystemExit("Active synthetic tenant and password account required")
        existing_factor = totp.factor_for(session, credential)
        if existing_factor is not None and existing_factor.enabled:
            raise SystemExit("Authenticator already enrolled; no replacement made")
        tenant_id = tenant.id
    secret = secrets.token_bytes(20)
    encoded = base64.b32encode(secret).decode("ascii")
    print("PRIVATE AUTHENTICATOR SETUP: do not paste this screen into chat or save it in reports.")
    print("Add a manual account in your authenticator app: FinAgent local synthetic reviewer.")
    print("Type: time-based; SHA1; 6 digits; 30 seconds.")
    uri = (
        f"otpauth://totp/{quote('FinAgent:Local reviewer')}?secret={encoded}"
        "&issuer=FinAgent&algorithm=SHA1&digits=6&period=30"
    )
    if os.environ.get("FINAGENT_TOTP_QR_WINDOW") == "true":
        print("A private QR window will open. Scan it, then close it to continue.")
        _show_private_qr(uri)
    else:
        print("Setup key: " + encoded)
    code = getpass.getpass("Authenticator code (hidden): ").strip()
    counter = totp.matching_counter(secret, code, datetime.now(UTC))
    if counter is None:
        raise SystemExit("Enrollment code not accepted; no factor saved")
    with transaction(factory) as session:
        # Lock the principal to serialize competing owner enrollment attempts.
        principal = session.scalar(select(Principal).where(Principal.id == principal_id).with_for_update())
        tenant = session.get(Tenant, tenant_id)
        credential = session.scalar(
            select(PasswordCredential).where(PasswordCredential.principal_id == principal_id)
        )
        if (
            principal is None
            or principal.tenant_id != tenant_id
            or principal.kind != "USER"
            or principal.status != "ACTIVE"
            or tenant is None
            or tenant.status != "ACTIVE"
            or not tenant.is_synthetic
            or credential is None
            or not credential.enabled
            or ((current := totp.factor_for(session, credential, lock=True)) is not None and current.enabled)
        ):
            raise SystemExit("Account changed during enrollment; no factor saved")
        if current is None:
            factor = TotpFactor(
                tenant_id=tenant_id,
                principal_id=principal_id,
                encrypted_secret=totp.seal(settings, tenant_id, principal_id, secret),
                last_counter=counter,
            )
            session.add(factor)
        else:
            factor = current
            factor.encrypted_secret = totp.seal(settings, tenant_id, principal_id, secret)
            factor.enabled, factor.version, factor.last_counter = True, factor.version + 1, counter
            factor.failed_attempts, factor.locked_until = 0, None
        session.flush()
        audit.record(
            session,
            tenant_id=tenant_id,
            action="totp_enrolled",
            object_type="totp_factor",
            object_id=str(factor.id),
            outcome="SUCCESS",
            actor_principal_id=None,
            actor_kind="SYSTEM",
            details={"reason": "Owner-supervised authenticator possession verified; no session elevated"},
        )
    print("AUTHENTICATOR_ENROLLED; NO_SESSION_ELEVATED; EXISTING_ROLES_UNCHANGED")


if __name__ == "__main__":
    main("revoke" if sys.argv[1:] == ["--revoke"] else "enroll" if not sys.argv[1:] else "invalid")

"""Idempotent four-user industry demo seeder for MailPilot.

Creates four realistic regular user accounts across Personal/Freelance,
Healthcare/Hospital, E-commerce, and IT/Corporate industries and processes 25
realistic synthetic emails (6 + 6 + 7 + 6) through the genuine NLP,
classification, urgency, flagging, and selective support-ticket pipeline.

Run via:
    python -m app.services.seed_demo
"""

from __future__ import annotations

import argparse
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from html import escape
import os
from pathlib import Path
import secrets
from typing import Any

from sqlalchemy.orm import Session

from app.database import SessionLocal, engine, seed_default_settings
from app.routes.auth import DEFAULT_USER_PREFERENCES
from app.models import (
    Activity,
    AuditLog,
    Email,
    Feedback,
    GmailConnection,
    Incident,
    Organization,
    Settings,
    Ticket,
    User,
    UserSession,
)
from app.routes.emails import process_single_email
from app.schemas import EmailIngestRequest
from app.services.auth import hash_password


BACKEND_DIR = Path(__file__).resolve().parents[2]
ENV_DEMO_PATH = BACKEND_DIR / ".env.demo"


@dataclass(frozen=True)
class DemoUserSpec:
    key: str
    env_pw_var: str
    full_name: str
    email: str
    industry: str
    occupation: str
    workspace_name: str


@dataclass(frozen=True)
class DemoEmailSpec:
    message_id: str
    gmail_message_id: str
    gmail_thread_id: str
    sender_name: str
    sender_email: str
    subject: str
    body: str
    hours_ago: float
    is_read: bool


DEMO_USER_SPECS: tuple[DemoUserSpec, ...] = (
    DemoUserSpec(
        key="freelancer",
        env_pw_var="DEMO_PW_ALEX",
        full_name="Alex Morgan",
        email="alex.freelancer@demo.mailpilot.test",
        industry="personal",
        occupation="Freelance Designer / Developer",
        workspace_name="Alex's Personal Workspace",
    ),
    DemoUserSpec(
        key="healthcare",
        env_pw_var="DEMO_PW_SARAH",
        full_name="Dr. Sarah Williams",
        email="sarah.hospital@demo.mailpilot.test",
        industry="healthcare",
        occupation="Hospital Administrator",
        workspace_name="Sarah's Hospital Workspace",
    ),
    DemoUserSpec(
        key="ecommerce",
        env_pw_var="DEMO_PW_DAVID",
        full_name="David Carter",
        email="david.store@demo.mailpilot.test",
        industry="ecommerce",
        occupation="Online Store Owner",
        workspace_name="David's E-commerce Workspace",
    ),
    DemoUserSpec(
        key="corporate",
        env_pw_var="DEMO_PW_MICHAEL",
        full_name="Michael Anderson",
        email="michael.it@demo.mailpilot.test",
        industry="corporate",
        occupation="IT Operations Manager",
        workspace_name="Michael's IT Workspace",
    ),
)


DEMO_EMAILS_BY_USER: dict[str, tuple[DemoEmailSpec, ...]] = {
    # USER 1 — Personal / Freelancer (exactly 6 emails)
    "alex.freelancer@demo.mailpilot.test": (
        DemoEmailSpec(
            message_id="<demo-u1-e1@mailpilot.test>",
            gmail_message_id="demo-gmail-u1-e1",
            gmail_thread_id="demo-thr-u1-e1",
            sender_name="DesignBundle Deals",
            sender_email="promo@designbundle.io",
            subject="Exclusive Design Tools — 40% Off This Week",
            body=(
                "Hi Alex,\n\n"
                "Unlock our seasonal creative bundle with 40% off this week on vector icon packs, "
                "Figma UI kits, and prototyping design tools. This limited-time promotional offer ends Sunday.\n\n"
                "Claim your member discount anytime — unsubscribe anytime from promotional mail."
            ),
            hours_ago=62.0,
            is_read=True,
        ),
        DemoEmailSpec(
            message_id="<demo-u1-e2@mailpilot.test>",
            gmail_message_id="demo-gmail-u1-e2",
            gmail_thread_id="demo-thr-u1-e2",
            sender_name="CreativeSuite Team",
            sender_email="offers@creativesuite.co",
            subject="Upgrade Your Creative Workspace Today",
            body=(
                "Hello Alex,\n\n"
                "Upgrade your creative workspace subscription today to unlock cloud asset libraries, "
                "custom typography packs, and interactive wireframe presets with 25% promotional pricing.\n\n"
                "Explore pro suite plans at your convenience."
            ),
            hours_ago=49.0,
            is_read=True,
        ),
        DemoEmailSpec(
            message_id="<demo-u1-e3@mailpilot.test>",
            gmail_message_id="demo-gmail-u1-e3",
            gmail_thread_id="demo-thr-u1-e3",
            sender_name="Rachel Green",
            sender_email="rachel@brightleafmedia.com",
            subject="Website Design Project — Updated Requirements",
            body=(
                "Hi Alex,\n\n"
                "Please find the updated requirements for our website design project. "
                "Could you review the revised homepage hero layout and confirm the milestone schedule "
                "for the portfolio gallery sections?"
            ),
            hours_ago=31.0,
            is_read=True,
        ),
        DemoEmailSpec(
            message_id="<demo-u1-e4@mailpilot.test>",
            gmail_message_id="demo-gmail-u1-e4",
            gmail_thread_id="demo-thr-u1-e4",
            sender_name="Marcus Vance",
            sender_email="marcus@northstarstudio.co",
            subject="Meeting Confirmation for Client Project",
            body=(
                "Hi Alex,\n\n"
                "Confirming our client project design discussion scheduled for Thursday at 3:00 PM IST. "
                "Please confirm your availability for the project walkthrough and send any agenda notes."
            ),
            hours_ago=22.0,
            is_read=False,
        ),
        DemoEmailSpec(
            message_id="<demo-u1-e5@mailpilot.test>",
            gmail_message_id="demo-gmail-u1-e5",
            gmail_thread_id="demo-thr-u1-e5",
            sender_name="Elena Rostova",
            sender_email="elena@verveagency.com",
            subject="Feedback on the Initial Design Submission",
            body=(
                "Hi Alex,\n\n"
                "Thank you for sending the initial design submission. The typography hierarchy and palette "
                "look strong. Please refine the mobile spacing on the pricing cards and tighten the footer "
                "contrast before next week's client review."
            ),
            hours_ago=14.0,
            is_read=False,
        ),
        DemoEmailSpec(
            message_id="<demo-u1-e6@mailpilot.test>",
            gmail_message_id="demo-gmail-u1-e6",
            gmail_thread_id="demo-thr-u1-e6",
            sender_name="Dan Miller",
            sender_email="dan@apexlaunch.io",
            subject="URGENT: Final Website Delivery Required by Tomorrow",
            body=(
                "Hi Alex,\n\n"
                "Urgent reminder that the final website delivery is required by tomorrow at 5:00 PM IST "
                "because our public product launch is moving ahead. Please prioritize exporting the responsive "
                "checkout assets and production build right away."
            ),
            hours_ago=3.0,
            is_read=False,
        ),
    ),
    # USER 2 — Healthcare / Hospital (exactly 6 emails)
    "sarah.hospital@demo.mailpilot.test": (
        DemoEmailSpec(
            message_id="<demo-u2-e1@mailpilot.test>",
            gmail_message_id="demo-gmail-u2-e1",
            gmail_thread_id="demo-thr-u2-e1",
            sender_name="Hospital Staffing Desk",
            sender_email="roster@mercygeneral.org",
            subject="Nursing Staff Duty Roster for Next Week",
            body=(
                "Dear Dr. Williams,\n\n"
                "Attached is the updated nursing staff duty roster and ward shift rotation for next week "
                "across Outpatient, General Ward, and Recovery units. Please inform staffing coordination "
                "if shift swaps are needed."
            ),
            hours_ago=54.0,
            is_read=True,
        ),
        DemoEmailSpec(
            message_id="<demo-u2-e2@mailpilot.test>",
            gmail_message_id="demo-gmail-u2-e2",
            gmail_thread_id="demo-thr-u2-e2",
            sender_name="Linda Hart",
            sender_email="linda.hart@gmail.com",
            subject="Complaint Regarding Delayed Appointment",
            body=(
                "Dear Hospital Administration,\n\n"
                "I am writing to submit a formal complaint regarding my delayed outpatient appointment "
                "(REF #APT-2041). I arrived on time at the clinic reception and waited over 75 minutes without "
                "any scheduling update. Please investigate and share an explanation."
            ),
            hours_ago=20.0,
            is_read=False,
        ),
        DemoEmailSpec(
            message_id="<demo-u2-e3@mailpilot.test>",
            gmail_message_id="demo-gmail-u2-e3",
            gmail_thread_id="demo-thr-u2-e3",
            sender_name="Rohan Mehta",
            sender_email="rohan.mehta@gmail.com",
            subject="URGENT: Complaint About Incorrect Patient Report",
            body=(
                "Urgent Administrative Request:\n\n"
                "I noticed a serious discrepancy on my uploaded lab results / patient report REF #APT-2088. "
                "The recorded patient age and specimen timestamp appear incorrect. Please arrange an immediate "
                "administrative review by authorised hospital staff."
            ),
            hours_ago=6.0,
            is_read=False,
        ),
        DemoEmailSpec(
            message_id="<demo-u2-e4@mailpilot.test>",
            gmail_message_id="demo-gmail-u2-e4",
            gmail_thread_id="demo-thr-u2-e4",
            sender_name="ClinicBoosters Growth",
            sender_email="growth@clinicboosters.biz",
            subject="Special Discount on Hospital Marketing Software",
            body=(
                "Hello Dr. Williams,\n\n"
                "Take advantage of our special discount on hospital marketing software! This limited-time "
                "promotional offer includes automated newsletter campaigns and SEO tools. Unsubscribe anytime."
            ),
            hours_ago=41.0,
            is_read=True,
        ),
        DemoEmailSpec(
            message_id="<demo-u2-e5@mailpilot.test>",
            gmail_message_id="demo-gmail-u2-e5",
            gmail_thread_id="demo-thr-u2-e5",
            sender_name="MedVendor Promotions",
            sender_email="deals@medvendorpro.com",
            subject="Exclusive Healthcare Business Promotion",
            body=(
                "Dear Healthcare Leader,\n\n"
                "Exclusive healthcare business promotion this month: save 30% off clinic lobby signage, "
                "reception brochures, and office stationery bundles with our promotional pricing catalog."
            ),
            hours_ago=29.0,
            is_read=True,
        ),
        DemoEmailSpec(
            message_id="<demo-u2-e6@mailpilot.test>",
            gmail_message_id="demo-gmail-u2-e6",
            gmail_thread_id="demo-thr-u2-e6",
            sender_name="Ward B Triage Desk",
            sender_email="triage.desk@mercygeneral.org",
            subject="EMERGENCY: Immediate Assistance Required",
            body=(
                "SYNTHETIC DEMO RECORD — Immediate Emergency Triage Alert:\n\n"
                "An authorised clinical contact in West Wing Ward B reports an acute patient emergency "
                "involving severe chest pain and respiratory distress and requests immediate on-site "
                "hospital staff assistance right now."
            ),
            hours_ago=1.5,
            is_read=False,
        ),
    ),
    # USER 3 — E-commerce Business Owner (exactly 7 emails)
    "david.store@demo.mailpilot.test": (
        DemoEmailSpec(
            message_id="<demo-u3-e1@mailpilot.test>",
            gmail_message_id="demo-gmail-u3-e1",
            gmail_thread_id="demo-thr-u3-e1",
            sender_name="Priya Nair",
            sender_email="priya.nair@gmail.com",
            subject="Product Received Damaged — Order #EC1001",
            body=(
                "Hello Support,\n\n"
                "My ceramic espresso set for Order #EC1001 arrived today with a damaged box and a cracked "
                "glass carafe inside. Could you please assist me with replacement options?"
            ),
            hours_ago=18.0,
            is_read=False,
        ),
        DemoEmailSpec(
            message_id="<demo-u3-e2@mailpilot.test>",
            gmail_message_id="demo-gmail-u3-e2",
            gmail_thread_id="demo-thr-u3-e2",
            sender_name="Karthik Rao",
            sender_email="karthik.rao@yahoo.com",
            subject="URGENT: My Order #EC1002 Has Not Arrived",
            body=(
                "This is urgent — my Order #EC1002 was supposed to be delivered five days ago and still "
                "has not arrived. Courier tracking appears stuck in transit. Please check with the carrier "
                "and send an update ASAP."
            ),
            hours_ago=9.0,
            is_read=False,
        ),
        DemoEmailSpec(
            message_id="<demo-u3-e3@mailpilot.test>",
            gmail_message_id="demo-gmail-u3-e3",
            gmail_thread_id="demo-thr-u3-e3",
            sender_name="Meera Shah",
            sender_email="meera.shah@outlook.com",
            subject="Product Availability — Wireless Headphones",
            body=(
                "Hi team,\n\n"
                "I am looking at the StudioPro Wireless Headphones (Matte Black) on your storefront. "
                "Could you let me know if that model is currently in stock or when the next shipment arrives?"
            ),
            hours_ago=38.0,
            is_read=True,
        ),
        DemoEmailSpec(
            message_id="<demo-u3-e4@mailpilot.test>",
            gmail_message_id="demo-gmail-u3-e4",
            gmail_thread_id="demo-thr-u3-e4",
            sender_name="Arjun Kapoor",
            sender_email="arjun.kapoor@gmail.com",
            subject="Question About Product Warranty",
            body=(
                "Hello,\n\n"
                "I purchased the PureAir Smart Purifier last month under Order #EC0988. "
                "Could you confirm the exact warranty period and whether motor servicing is covered "
                "under standard warranty terms?"
            ),
            hours_ago=26.0,
            is_read=False,
        ),
        DemoEmailSpec(
            message_id="<demo-u3-e5@mailpilot.test>",
            gmail_message_id="demo-gmail-u3-e5",
            gmail_thread_id="demo-thr-u3-e5",
            sender_name="Neha Verma",
            sender_email="neha.verma@gmail.com",
            subject="Refund Request for Order #EC1003",
            body=(
                "Hi Support,\n\n"
                "I am requesting a refund for Order #EC1003 because my card was charged twice during checkout "
                "and I received duplicate confirmation emails. Please review the payment records and let me "
                "know how to proceed."
            ),
            hours_ago=5.0,
            is_read=False,
        ),
        DemoEmailSpec(
            message_id="<demo-u3-e6@mailpilot.test>",
            gmail_message_id="demo-gmail-u3-e6",
            gmail_thread_id="demo-thr-u3-e6",
            sender_name="Global Prize Desk",
            sender_email="claims@winner-rewards.xyz",
            subject="Congratulations! You Have Won a Free Business Prize",
            body=(
                "CONGRATULATIONS! Click here immediately to claim your FREE $5,000 business prize grant! "
                "Verify your bank account credentials and login password within 24 hours before your reward "
                "expires at http://bit.ly/claim-biz-prize-now."
            ),
            hours_ago=44.0,
            is_read=True,
        ),
        DemoEmailSpec(
            message_id="<demo-u3-e7@mailpilot.test>",
            gmail_message_id="demo-gmail-u3-e7",
            gmail_thread_id="demo-thr-u3-e7",
            sender_name="Traffic Boosters SEO",
            sender_email="partner@traffic-boosters.biz",
            subject="Exclusive Marketing Partnership — Limited-Time Offer",
            body=(
                "Exclusive marketing partnership! Buy 50,000 guaranteed SEO backlinks and instant store visitors "
                "today! Act now on this limited-time offer and earn $5,000 daily — wire payment now at "
                "http://promo.fake-traffic.tk/offer."
            ),
            hours_ago=33.0,
            is_read=True,
        ),
    ),
    # USER 4 — IT / Industry Professional (exactly 6 emails)
    "michael.it@demo.mailpilot.test": (
        DemoEmailSpec(
            message_id="<demo-u4-e1@mailpilot.test>",
            gmail_message_id="demo-gmail-u4-e1",
            gmail_thread_id="demo-thr-u4-e1",
            sender_name="CloudCore On-Call SRE",
            sender_email="oncall@cloudcore-ops.com",
            subject="CRITICAL: Production Server Is Currently Unavailable",
            body=(
                "CRITICAL OUTAGE ALERT:\n\n"
                "Our primary production server cluster (Incident #INC-901) is completely down and "
                "currently unavailable across primary API regions. Customer portal authentication and "
                "multiple core business operations are affected immediately."
            ),
            hours_ago=1.2,
            is_read=False,
        ),
        DemoEmailSpec(
            message_id="<demo-u4-e2@mailpilot.test>",
            gmail_message_id="demo-gmail-u4-e2",
            gmail_thread_id="demo-thr-u4-e2",
            sender_name="CloudCore SecOps",
            sender_email="secops@cloudcore-ops.com",
            subject="HIGH PRIORITY: Suspicious Login Attempts Detected",
            body=(
                "Security Operations Alert:\n\n"
                "Our SIEM detected multiple suspicious login attempts and repeated unauthorized access "
                "probes targeting the corporate VPN gateway over the past 20 minutes. Immediate "
                "investigation by security operations is required."
            ),
            hours_ago=2.8,
            is_read=False,
        ),
        DemoEmailSpec(
            message_id="<demo-u4-e3@mailpilot.test>",
            gmail_message_id="demo-gmail-u4-e3",
            gmail_thread_id="demo-thr-u4-e3",
            sender_name="Release Engineering",
            sender_email="release@cloudcore-ops.com",
            subject="Deployment Approval Required Before Release Deadline",
            body=(
                "Hi Michael,\n\n"
                "Deployment approval is required before today's 6:00 PM IST software release deadline for "
                "platform build v4.2. All automated staging tests are green; please sign off when ready."
            ),
            hours_ago=5.5,
            is_read=False,
        ),
        DemoEmailSpec(
            message_id="<demo-u4-e4@mailpilot.test>",
            gmail_message_id="demo-gmail-u4-e4",
            gmail_thread_id="demo-thr-u4-e4",
            sender_name="FinLedger DevOps",
            sender_email="devops@finledger.io",
            subject="Client Reports API Integration Failure",
            body=(
                "Hi Michael,\n\n"
                "Our enterprise client (Account ACC-7710) reports an API integration failure returning "
                "HTTP 502 gateway errors on invoice webhook sync since 09:15 IST, blocking their normal "
                "daily reconciliation workflow."
            ),
            hours_ago=8.0,
            is_read=False,
        ),
        DemoEmailSpec(
            message_id="<demo-u4-e5@mailpilot.test>",
            gmail_message_id="demo-gmail-u4-e5",
            gmail_thread_id="demo-thr-u4-e5",
            sender_name="Release PM Team",
            sender_email="pm@cloudcore-ops.com",
            subject="Weekly Software Development Progress Report",
            body=(
                "Hi Michael,\n\n"
                "Here is the weekly software development progress report covering completed sprint tasks, "
                "merged pull requests, automated coverage metrics, and upcoming QA milestones for next week."
            ),
            hours_ago=36.0,
            is_read=True,
        ),
        DemoEmailSpec(
            message_id="<demo-u4-e6@mailpilot.test>",
            gmail_message_id="demo-gmail-u4-e6",
            gmail_thread_id="demo-thr-u4-e6",
            sender_name="RackCloud Promotions",
            sender_email="sales@rackcloud-deals.com",
            subject="Save 35% on Enterprise Cloud Hosting Plans",
            body=(
                "Promotional Offer for IT Teams:\n\n"
                "Save 35% on enterprise cloud hosting and dedicated server bundles with our limited-time "
                "promotional discount this quarter. Compare plans or unsubscribe anytime."
            ),
            hours_ago=51.0,
            is_read=True,
        ),
    ),
}


def _read_local_demo_passwords() -> dict[str, str]:
    """Read previously stored local demo passwords from gitignored backend/.env.demo if present."""
    existing: dict[str, str] = {}
    if ENV_DEMO_PATH.exists():
        for raw_line in ENV_DEMO_PATH.read_text(encoding="utf-8").splitlines():
            line = raw_line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            k, v = line.split("=", 1)
            k = k.strip()
            v = v.strip()
            if k and v:
                existing[k] = v
    return existing


def _resolve_user_password(spec: DemoUserSpec, file_env: dict[str, str]) -> str:
    """Resolve a demo user's initial password from env/local file or generate a strong random one."""
    from_env = (os.getenv(spec.env_pw_var) or os.getenv("DEMO_USER_PASSWORD") or "").strip()
    if from_env:
        return from_env
    from_file = (file_env.get(spec.env_pw_var) or "").strip()
    if from_file:
        return from_file
    return f"Mp!{secrets.token_urlsafe(9)}"


def _write_local_demo_env(credentials: list[dict[str, str]]) -> None:
    """Persist local demo credentials into gitignored backend/.env.demo (never committed)."""
    lines = [
        "# Local MailPilot 4-User Demo Credentials (gitignored — do not commit)",
    ]
    for item in credentials:
        lines.append(f"# {item['full_name']} ({item['industry']}): {item['email']}")
        lines.append(f"{item['env_pw_var']}={item['password']}")
    ENV_DEMO_PATH.write_text("\n".join(lines) + "\n", encoding="utf-8")


def _cleanup_demo_user_records(db: Session, demo_emails: tuple[str, ...]) -> int:
    """Safely delete only the four demo accounts and their isolated workspaces when recreate=True."""
    users = db.query(User).filter(User.email.in_(demo_emails)).all()
    if not users:
        return 0

    user_ids = [u.id for u in users]
    org_ids = [u.organization_id for u in users if u.organization_id is not None]

    # Safety guard: only delete personal demo workspaces belonging exclusively to demo_emails
    protected = (
        db.query(User.id)
        .filter(User.organization_id.in_(org_ids), ~User.email.in_(demo_emails))
        .all()
        if org_ids
        else []
    )
    if protected:
        raise RuntimeError(
            "Refusing to delete workspace shared with non-demo user accounts."
        )

    db.query(UserSession).filter(UserSession.user_id.in_(user_ids)).delete(synchronize_session=False)
    db.query(Feedback).filter(Feedback.user_id.in_(user_ids)).delete(synchronize_session=False)
    db.query(GmailConnection).filter(GmailConnection.user_id.in_(user_ids)).delete(synchronize_session=False)
    db.query(AuditLog).filter(AuditLog.user_id.in_(user_ids)).delete(synchronize_session=False)
    db.query(Activity).filter(Activity.user_id.in_(user_ids)).delete(synchronize_session=False)

    if org_ids:
        db.query(AuditLog).filter(AuditLog.organization_id.in_(org_ids)).delete(synchronize_session=False)
        db.query(Activity).filter(Activity.organization_id.in_(org_ids)).delete(synchronize_session=False)
        db.query(Email).filter(Email.organization_id.in_(org_ids)).delete(synchronize_session=False)
        db.query(Ticket).filter(Ticket.organization_id.in_(org_ids)).delete(synchronize_session=False)
        db.query(Incident).filter(Incident.organization_id.in_(org_ids)).delete(synchronize_session=False)
        db.query(Settings).filter(Settings.organization_id.in_(org_ids)).delete(synchronize_session=False)

    db.query(User).filter(User.id.in_(user_ids)).delete(synchronize_session=False)
    if org_ids:
        db.query(Organization).filter(Organization.id.in_(org_ids)).delete(synchronize_session=False)
    db.commit()
    return len(users)


def seed_four_industry_demos(
    db: Session,
    *,
    recreate: bool = False,
    write_local_env: bool = True,
) -> dict[str, Any]:
    """Idempotently create the four demo regular users and 25 industry-specific emails."""
    demo_email_tuple = tuple(spec.email for spec in DEMO_USER_SPECS)
    removed_users = 0
    if recreate:
        removed_users = _cleanup_demo_user_records(db, demo_email_tuple)

    file_env = _read_local_demo_passwords() if write_local_env else {}
    now_utc = datetime.now(timezone.utc)

    created_users = 0
    reused_users = 0
    created_emails = 0
    skipped_emails = 0
    created_tickets = 0
    credentials_summary: list[dict[str, str]] = []
    per_user_summary: list[dict[str, Any]] = []

    for spec in DEMO_USER_SPECS:
        raw_pw = _resolve_user_password(spec, file_env)
        user = db.query(User).filter(User.email == spec.email).first()
        if user is None:
            org = Organization(
                is_personal=True,
                name=spec.workspace_name,
                industry=spec.industry,
                org_type=spec.occupation,
                timezone="Asia/Kolkata",
                size="1",
            )
            db.add(org)
            db.flush()

            user = User(
                organization_id=org.id,
                full_name=spec.full_name,
                email=spec.email,
                password_hash=hash_password(raw_pw),
                role="personal_user",
                industry=spec.industry,
                preferences=dict(DEFAULT_USER_PREFERENCES),
                is_active=True,
            )
            db.add(user)
            db.flush()
            org.owner_user_id = user.id
            seed_default_settings(db, organization_id=org.id, industry=org.industry)
            db.add(
                Activity(
                    user_id=user.id,
                    organization_id=org.id,
                    ticket_id=None,
                    activity_type="user_registered",
                    description=f"Seeded industry demo user: {user.full_name} ({user.email}, {user.industry}).",
                )
            )
            db.commit()
            db.refresh(org)
            db.refresh(user)
            created_users += 1
        else:
            org = db.query(Organization).filter(Organization.id == user.organization_id).first()
            user.role = "personal_user"
            user.industry = spec.industry
            if org is not None:
                org.industry = spec.industry
                org.name = spec.workspace_name
                org.org_type = spec.occupation
            db.commit()
            reused_users += 1

        assert org is not None
        credentials_summary.append(
            {
                "full_name": spec.full_name,
                "email": spec.email,
                "industry": spec.industry,
                "occupation": spec.occupation,
                "workspace": org.name,
                "role": user.role,
                "env_pw_var": spec.env_pw_var,
                "password": raw_pw,
            }
        )

        user_emails_created = 0
        user_emails_skipped = 0
        user_tickets_created = 0

        for email_spec in DEMO_EMAILS_BY_USER[spec.email]:
            already_present = (
                db.query(Email)
                .filter(
                    Email.organization_id == org.id,
                    Email.message_id == email_spec.message_id,
                )
                .first()
            )
            if already_present is not None:
                skipped_emails += 1
                user_emails_skipped += 1
                continue

            received_ts = now_utc - timedelta(hours=email_spec.hours_ago)
            html_paragraphs = "".join(
                f"<p>{escape(line)}</p>"
                for line in email_spec.body.splitlines()
                if line.strip()
            )
            ingest_payload = EmailIngestRequest(
                message_id=email_spec.message_id,
                sender_name=email_spec.sender_name,
                sender_email=email_spec.sender_email,
                subject=email_spec.subject,
                body=email_spec.body,
                received_at=received_ts,
            )
            res = process_single_email(
                db,
                ingest_payload,
                organization_id=org.id,
                user_id=user.id,
                source="demo_seed",
                gmail_message_id=email_spec.gmail_message_id,
                gmail_thread_id=email_spec.gmail_thread_id,
                recipient_email=user.email,
                html_body_safe=f'<div class="mailpilot-email">{html_paragraphs}</div>',
                headers_json={
                    "X-MailPilot-Demo-Industry": spec.industry,
                    "To": user.email,
                    "From": f"{email_spec.sender_name} <{email_spec.sender_email}>",
                },
            )
            if not res.is_duplicate:
                created_emails += 1
                user_emails_created += 1
                if res.outcome == "ticket_created":
                    created_tickets += 1
                    user_tickets_created += 1
                if email_spec.is_read:
                    stored = db.query(Email).filter(Email.id == res.email.id).first()
                    if stored is not None:
                        stored.is_read = True
                        stored.is_opened = True
                        stored.read_at = received_ts + timedelta(minutes=15)
                        db.commit()
            else:
                skipped_emails += 1
                user_emails_skipped += 1

        total_user_emails = db.query(Email).filter(Email.organization_id == org.id).count()
        total_user_tickets = db.query(Ticket).filter(Ticket.organization_id == org.id).count()
        per_user_summary.append(
            {
                "email": spec.email,
                "industry": spec.industry,
                "organization_id": org.id,
                "created_emails": user_emails_created,
                "skipped_emails": user_emails_skipped,
                "created_tickets": user_tickets_created,
                "total_emails": total_user_emails,
                "total_tickets": total_user_tickets,
            }
        )

    if write_local_env and credentials_summary:
        _write_local_demo_env(credentials_summary)

    return {
        "dialect": engine.dialect.name,
        "removed_users": removed_users,
        "created_users": created_users,
        "reused_users": reused_users,
        "created_emails": created_emails,
        "skipped_emails": skipped_emails,
        "created_tickets": created_tickets,
        "credentials": credentials_summary,
        "per_user": per_user_summary,
    }


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Idempotently seed 4 industry demo users and 25 classified emails into MailPilot DB."
    )
    parser.add_argument(
        "--recreate",
        action="store_true",
        help="Safely remove existing @demo.mailpilot.test users/workspaces before recreating them.",
    )
    args = parser.parse_args()

    with SessionLocal() as db:
        result = seed_four_industry_demos(db, recreate=args.recreate, write_local_env=True)

    print(f"Database dialect: {result['dialect']}")
    print(
        f"Users -> created={result['created_users']}, reused={result['reused_users']}, "
        f"removed={result['removed_users']}"
    )
    print(
        f"Emails -> created={result['created_emails']}, skipped={result['skipped_emails']}, "
        f"tickets_created={result['created_tickets']}"
    )
    print("\nPer-user DB totals:")
    for row in result["per_user"]:
        print(
            f"  - {row['email']} ({row['industry']}, org={row['organization_id']}): "
            f"total_emails={row['total_emails']}, total_tickets={row['total_tickets']}"
        )
    print("\nLocal demo credentials saved to backend/.env.demo (gitignored):")
    for cred in result["credentials"]:
        print(
            f"  - {cred['full_name']} | {cred['industry']} | {cred['email']} | "
            f"password={cred['password']} | role={cred['role']}"
        )


if __name__ == "__main__":
    main()

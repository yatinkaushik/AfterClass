"""Double Date examples for fresh development databases containing fictional accounts."""
from datetime import timedelta

from app.models.double_dates import (
    DatePlan, Group, GroupMember, GroupMessage, GroupVibe, InterestApproval, Pair, PairApproval,
    PairInterest, PairInvitation, PairRevision, PairSeat, PlanApproval, PlanPreference, PlanRevision, VibeAnswer,
)
from app.services.chat import send_digest
from app.services.double_date_content import PLAN_MENUS, QUESTIONS, date_options
from app.services.double_dates import fresh_id, invite_digest, members, new_code, pairs_allowed, roster


def seed_double_date_examples(db, users, now):
    definitions = (
        ("arjun.cs", "nikhil.it", "The Coffee and Chess Club", "Fast games, slow coffee and a plan everyone can help choose."),
        ("aanya.arch", "tanya.cse", "Weekend Sketchbooks", "Two friends who bring pencils to cafés and snacks to board games."),
        ("shruti.ai", "ishita.biotech", "The Weekend Plot Twist", "Up for campus festivals and a good first question."),
        ("kavya.mba", "palak.mba", "The Café Regulars", "Two friends who always leave room for a second cup of coffee."),
    )
    pairs = []
    for first, second, name, intro in definitions:
        people = [users[handle] for handle in (first, second)]
        if not all(person.email.endswith("@demo.afterclass.example") for person in people):
            return
        a, b = sorted(people, key=lambda user: user.id)
        row = Pair(id=fresh_id(), campus_id=a.campus_id, first_id=a.id, second_id=b.id, published=1)
        db.add(row)
        db.flush()
        for uid in members(row):
            db.add(PairSeat(user_id=uid, pair_id=row.id))
        db.add(PairRevision(pair_id=row.id, version=1, created_at=now, content={
            "name": name, "intro": intro, "interests": ["Coffee", "Board games", "Sketching" if "Sketchbooks" in name else "Trivia"],
            "activities": ["Coffee", "Board games"], "budget": "Under ₹200", "availability": ["Weekends"],
            "date_preference": "A short game and time to talk", "prompts": {"challenge": "A quick game where nobody has to learn many rules"},
        }))
        db.flush()
        db.add_all(PairApproval(pair_id=row.id, version=1, user_id=uid) for uid in members(row))
        pairs.append(row)
    sender, recipient = users["farhan.cs"], users["omkar.law"]
    db.add(PairInvitation(id=fresh_id(), open_sender=sender.id, sender_id=sender.id, recipient_id=recipient.id,
                          digest=invite_digest(new_code()), status="pending", expires_at=now + timedelta(hours=36)))
    db.flush()
    origin = pairs[0]
    peers = roster(db, {uid for pair in pairs for uid in members(pair)}, include_reports=True)

    def group(other, status):
        if not pairs_allowed(peers, origin, other):
            return None
        first, second = sorted((origin.id, other.id))
        room = Group(id=fresh_id(), first_pair=first, second_pair=second, live_key=f"{first}:{second}",
                     first_version=1, second_version=1, status=status, expires_at=now + timedelta(days=3))
        db.add(room)
        db.flush()
        for uid in members(origin) + members(other):
            db.add(GroupMember(group_id=room.id, user_id=uid, confirmed=status == "active"))
        db.flush()
        return room

    active = group(pairs[1], "active")
    group(pairs[2], "pending")
    toward = pairs[3]
    if pairs_allowed(peers, origin, toward):
        db.add(PairInterest(sender_pair=origin.id, target_pair=toward.id, sender_version=1, target_version=1,
                            status="proposed", expires_at=now + timedelta(days=5)))
        db.flush()
        db.add(InterestApproval(sender_pair=origin.id, target_pair=toward.id, user_id=origin.first_id))
    if not active:
        return

    all_users = members(origin) + members(pairs[1])
    content = "What makes a campus café good for a board game?"
    db.add(GroupMessage(group_id=active.id, sender_id=all_users[2], content=content, kind="text",
                        client_id=fresh_id(), digest=send_digest(content, "text", None), created_at=now))
    vibe = GroupVibe(id=fresh_id(), group_id=active.id, live_key=active.id, status="open", created_at=now,
                     expires_at=now + timedelta(days=7),
                     questions=[{"id": key, "prompt": prompt, "options": [a, b]} for key, prompt, a, b in QUESTIONS[:5]])
    db.add(vibe)
    db.flush()
    db.add(VibeAnswer(vibe_id=vibe.id, user_id=all_users[1], choices=[0, 1, 0, None, 1]))
    choices = {key: {"option": values[0], "strict": False} for key, values in PLAN_MENUS.items()}
    for status in ("agreed", "proposed"):
        plan = DatePlan(id=fresh_id(), group_id=active.id, live_key=active.id if status == "proposed" else None,
                        status=status, version=1, saved=status == "agreed", shared_at=now if status == "agreed" else None,
                        created_at=now)
        db.add(plan)
        db.flush()
        db.add(PlanRevision(plan_id=plan.id, version=1, proposal={"categories": date_options([choices] * 4), "venue": ""}))
        db.add_all(PlanPreference(plan_id=plan.id, user_id=uid, choices=choices) for uid in all_users)
        db.flush()
        if status == "agreed":
            db.add_all(PlanApproval(plan_id=plan.id, version=1, user_id=uid) for uid in all_users)

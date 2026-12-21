from mailroom import discord_layout as L
from mailroom.record import Record, account_of
from mailroom.safe_text import code_block
from mailroom.store import Approval, Due, Verdict


def _identity_fields(record: Record) -> list[dict[str, str]]:
    address = record.sender if record.sender else L.NO_ADDRESS
    sender = f"{record.sender_name} <{address}>" if record.sender_name else address
    subject = record.subject if record.subject else L.NO_SUBJECT
    return [
        {"name": L.FROM_NAME, "value": code_block(sender)},
        {"name": L.SUBJECT_NAME, "value": code_block(subject)},
    ]


def _colour(verdict: Verdict) -> int:
    extraction = verdict.extraction
    if extraction is not None and extraction.suspicious:
        return L.COLOR_SUSPECTED
    if extraction is None:
        return L.COLOR_UNREAD
    return L.COLOR_NORMAL


def _footer(record: Record, verdict: Verdict) -> str:
    if verdict.trusted:
        standing = L.TRUSTED_TEXT
    elif verdict.verified:
        standing = L.VERIFIED_TEXT
    else:
        standing = L.UNVERIFIED_TEXT
    provider = L.PROVIDER_NAMES[record.provider]
    account = account_of(record.message_id)
    if account is not None:
        provider = f"{provider} {account}"
    parts = [provider, standing]
    if verdict.bulk:
        parts.append(L.BULK_TEXT)
    return L.FOOTER_JOIN.join(parts)


def _button(action: str, label: str, style: int, item_id: str) -> dict[str, object]:
    return {
        "type": 2,
        "style": style,
        "label": label,
        "custom_id": f"{L.PREFIX}:{action}:{item_id}",
    }


def _open_button(record: Record) -> dict[str, object] | None:
    if len(record.link) > L.LINK_LIMIT:
        return None
    return {"type": 2, "style": L.LINK_STYLE, "label": L.OPEN_LABEL, "url": record.link}


def _deadline_line(due: Due | None, missing: str) -> str:
    if due is None:
        return missing
    shown = due.date.strftime(L.DATE_FORMAT)
    if due.time is not None:
        shown += due.time.strftime(L.TIME_FORMAT)
    return shown


def _summary(verdict: Verdict) -> str:
    extraction = verdict.extraction
    if extraction is not None:
        return code_block(extraction.summary)
    if verdict.outcome == "rejected":
        return L.UNREAD_TEXT.replace("{reason}", verdict.reason)
    return L.EXPIRED_TEXT


def _embed(
    title: str, record: Record, verdict: Verdict, fields: list[dict[str, str]]
) -> dict[str, object]:
    return {
        "title": title,
        "color": _colour(verdict),
        "fields": fields,
        "footer": {"text": _footer(record, verdict)},
    }


def _envelope(
    embed: dict[str, object],
    components: list[dict[str, object]],
    nonce: str | None = None,
) -> dict[str, object]:
    card: dict[str, object] = {
        "embeds": [embed],
        "components": components,
        "allowed_mentions": {"parse": []},
    }
    if nonce is not None:
        card["nonce"] = nonce[: L.NONCE_LENGTH]
        card["enforce_nonce"] = True
    return card


def checkpoint_message(record: Record, verdict: Verdict, item_id: str) -> dict[str, object]:
    extraction = verdict.extraction
    fields: list[dict[str, str]] = [
        *_identity_fields(record),
        {"name": L.SUMMARY_NAME, "value": _summary(verdict)},
    ]
    if extraction is not None and extraction.title:
        fields.append({"name": L.TASK_NAME, "value": code_block(extraction.title)})
    if extraction is not None and extraction.suspicious:
        fields.append({"name": L.WARNING_NAME, "value": code_block(extraction.suspicion_reason)})
    answers = [
        _button(action, label, style, item_id)
        for action, label, style in (*L.FIRST_ROW, *L.SECOND_ROW)
    ]
    second = answers[len(L.FIRST_ROW) :]
    open_email = _open_button(record)
    if open_email is not None:
        second.append(open_email)
    return _envelope(
        _embed(L.TITLE, record, verdict, fields),
        [
            {"type": 1, "components": answers[: len(L.FIRST_ROW)]},
            {"type": 1, "components": second},
        ],
        item_id,
    )


def followup_message(
    record: Record, verdict: Verdict, item_id: str, task_title: str
) -> dict[str, object]:
    fields: list[dict[str, str]] = [
        *_identity_fields(record),
        {"name": L.SUMMARY_NAME, "value": _summary(verdict)},
        {"name": L.FOLLOWUP_TASK_NAME, "value": code_block(task_title)},
    ]
    extraction = verdict.extraction
    if extraction is not None and extraction.suspicious:
        fields.append({"name": L.WARNING_NAME, "value": code_block(extraction.suspicion_reason)})
    first = [
        _button(action, label, style, item_id) for action, label, style in L.FOLLOWUP_FIRST_ROW
    ]
    second = [
        _button(action, label, style, item_id) for action, label, style in L.FOLLOWUP_SECOND_ROW
    ]
    open_email = _open_button(record)
    if open_email is not None:
        second.append(open_email)
    return _envelope(
        _embed(L.FOLLOWUP_TITLE, record, verdict, fields),
        [
            {"type": 1, "components": first},
            {"type": 1, "components": second},
        ],
        item_id,
    )


def answered_message(
    record: Record,
    verdict: Verdict,
    item_id: str,
    answer: str,
    title: str,
    task_title: str = "",
) -> dict[str, object]:
    if task_title:
        card = followup_message(record, verdict, item_id, task_title)
    else:
        card = checkpoint_message(record, verdict, item_id)
    embed = card["embeds"][0]
    shown = L.ANSWER_TEXT[answer]
    if answer in ("yes", "edit"):
        shown = shown + "\n" + code_block(title)
    embed["fields"].append({"name": L.ANSWER_NAME, "value": shown})
    full = card["components"][0]["components"][0]
    row = [full]
    open_email = _open_button(record)
    if open_email is not None:
        row.append(open_email)
    return _envelope(embed, [{"type": 1, "components": row}])


def checkpoint2_message(
    record: Record, verdict: Verdict, item_id: str, title: str
) -> dict[str, object]:
    fields: list[dict[str, str]] = [
        *_identity_fields(record),
        {"name": L.TASK_NAME, "value": code_block(title)},
        {"name": L.DEADLINE_NAME, "value": _deadline_line(verdict.due, L.NO_PROPOSAL_TEXT)},
    ]
    if verdict.due is not None:
        extraction = verdict.extraction
        evidence = (
            L.EVIDENCE_EXPIRED if extraction is None else code_block(extraction.deadline.quote)
        )
        fields.append({"name": L.EVIDENCE_NAME, "value": evidence})
    extraction = verdict.extraction
    if extraction is not None and extraction.suspicious:
        fields.append({"name": L.WARNING_NAME, "value": code_block(extraction.suspicion_reason)})
    buttons = [
        _button(action, label, style, item_id)
        for action, label, style in L.SECOND_BUTTONS
        if action != "approve" or verdict.due is not None
    ]
    components: list[dict[str, object]] = [{"type": 1, "components": buttons}]
    open_email = _open_button(record)
    if open_email is not None:
        components.append({"type": 1, "components": [open_email]})
    return _envelope(_embed(L.SECOND_TITLE, record, verdict, fields), components)


def combined_message(record: Record, verdict: Verdict, item_id: str) -> dict[str, object]:
    extraction = verdict.extraction
    fields = [
        *_identity_fields(record),
        {"name": L.SUMMARY_NAME, "value": code_block(extraction.summary)},
        {"name": L.TASK_NAME, "value": code_block(extraction.title)},
        {"name": L.DEADLINE_NAME, "value": _deadline_line(verdict.due, L.NO_PROPOSAL_TEXT)},
        {"name": L.EVIDENCE_NAME, "value": code_block(extraction.deadline.quote)},
    ]
    first = [
        _button(action, label, style, item_id) for action, label, style in L.COMBINED_FIRST_ROW
    ]
    second = [
        _button(action, label, style, item_id) for action, label, style in L.COMBINED_SECOND_ROW
    ]
    open_email = _open_button(record)
    if open_email is not None:
        second.append(open_email)
    return _envelope(
        _embed(L.COMBINED_TITLE, record, verdict, fields),
        [
            {"type": 1, "components": first},
            {"type": 1, "components": second},
        ],
        item_id,
    )


def approved_message(
    record: Record, verdict: Verdict, item_id: str, approval: Approval
) -> dict[str, object]:
    fields = [*_identity_fields(record)]
    if approval.outcome != "drop":
        fields.append({"name": L.TASK_NAME, "value": code_block(approval.title)})
        fields.append(
            {"name": L.DEADLINE_NAME, "value": _deadline_line(approval.due, L.NO_DEADLINE_TEXT)}
        )
    fields.append({"name": L.ANSWER_NAME, "value": L.APPROVAL_TEXT[approval.outcome]})
    action, label, style = L.SECOND_BUTTONS[0]
    row: list[dict[str, object]] = [_button(action, label, style, item_id)]
    open_email = _open_button(record)
    if open_email is not None:
        row.append(open_email)
    return _envelope(
        _embed(L.SECOND_TITLE, record, verdict, fields), [{"type": 1, "components": row}]
    )

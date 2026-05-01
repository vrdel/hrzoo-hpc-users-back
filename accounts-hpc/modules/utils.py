from accounts_hpc.db import User  # type: ignore
from accounts_hpc.shared import init as init_shared, shared
from typing import Any
from unidecode import unidecode

import aiohttp
import asyncio


MAIL_SSHKEY_OP_ADD = 'ADD'
MAIL_SSHKEY_OP_DEL = 'DEL'
MAIL_SSHKEY_OPS = (MAIL_SSHKEY_OP_ADD, MAIL_SSHKEY_OP_DEL)


def _mail_sshkey_entry(op, key_name):
    return f"{op}:{key_name}"


def normalize_mail_name_sshkey(user):
    """
       Keep mail_name_sshkey ordered while allowing only one ADD:key and one
       DEL:key entry for each key name.
    """
    normalized = list()
    seen = set()

    for entry in user.mail_name_sshkey or []:
        if not isinstance(entry, str) or ':' not in entry:
            continue

        op, key_name = entry.split(':', 1)
        if op not in MAIL_SSHKEY_OPS or not key_name:
            continue

        dedup_key = (op, key_name)
        if dedup_key in seen:
            continue

        normalized.append(_mail_sshkey_entry(op, key_name))
        seen.add(dedup_key)

    if normalized != user.mail_name_sshkey:
        user.mail_name_sshkey = normalized

    return normalized


def add_mail_name_sshkey(user, op, key_name):
    op = op.upper()
    if op not in MAIL_SSHKEY_OPS:
        raise ValueError(f"Invalid mail_name_sshkey operation: {op}")

    entries = normalize_mail_name_sshkey(user)
    entry = _mail_sshkey_entry(op, key_name)
    if entry in entries:
        return False

    user.mail_name_sshkey = entries + [entry]
    return True


def get_mail_name_sshkeys(user, op):
    op = op.upper()
    prefix = f"{op}:"
    return [
        entry.split(prefix, 1)[1]
        for entry in normalize_mail_name_sshkey(user)
        if entry.startswith(prefix)
    ]


def gen_username(first, last, session):
    """
       Taken from hrzoo-signup and used on manual creation of user
       via CLI helper tools
    """
    # ASCII convert
    name = only_alnum(unidecode(first.lower()))
    surname = only_alnum(unidecode(last.lower()))
    # take first char of name and first seven from surname
    username = name[0] + surname[:7]
    existing_usernames = session.query(User).filter(User.username_api == username)

    if username in existing_usernames:
        match = list()
        if len(username) < 8:
            match = list(filter(lambda u: u.startswith(username), existing_usernames))
        else:
            match = list(filter(lambda u: u.startswith(username[:-1]), existing_usernames))

        return username + str(len(match))

    else:
        return username


def chunk_list(lst):
    init_shared('utils.chunk_list()')

    for i in range(0, len(lst), shared.confopts['tasks']['db_chunks']):
        yield lst[i:i + shared.confopts['tasks']['db_chunks']]


def get_ssh_key_fingerprint(ssh_key):
    # How to get fingerprint from ssh key:
    # http://stackoverflow.com/a/6682934/175349
    # http://www.ietf.org/rfc/rfc4716.txt Section 4.
    import base64
    import hashlib

    key_body = base64.b64decode(ssh_key.strip().split()[1].encode('ascii'))
    fp_plain = hashlib.md5(key_body).hexdigest()  # noqa: S303
    return ':'.join(a + b for a, b in zip(fp_plain[::2], fp_plain[1::2]))


def only_alnum(s: str) -> str:
    if '-' in s:
        s = s.split('-')
        s = ''.join(s)
    if ' ' in s:
        s = s.split(' ')
        s = ''.join(s)

    return s


def check_error_statuses(fetched_data):
    if isinstance(fetched_data, list):
        for response in fetched_data:
            if (isinstance(response, aiohttp.ClientResponse)
                    and not (response.status >= 200 and response.status < 300)):
                return True
    elif (isinstance(fetched_data, aiohttp.ClientResponse)
            and not (response.status >= 200 and response.status < 300)):
        return True

    return False


def contains_exception(list: list[Exception]) -> tuple[bool, Any]:
    for a in list:
        if isinstance(a, Exception) or isinstance(a, asyncio.CancelledError):
            return (True, a)

    return (False, None)


def all_none(list: list) -> bool:
    if all(list):
        return False
    else:
        return True

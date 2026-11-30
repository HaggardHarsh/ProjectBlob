"""Restrict IPC credentials to the current Windows account and system admins."""

import ntsecuritycon
import pywintypes
import win32api
import win32con
import win32security

def current_user():
    token = win32security.OpenProcessToken(win32api.GetCurrentProcess(), win32con.TOKEN_QUERY)
    try:
        return win32security.GetTokenInformation(token, win32security.TokenUser)[0]
    finally:
        token.Close()

def private_directory(path):
    user = current_user()
    try:
        path.mkdir(parents=True)
    except FileExistsError:
        if not path.is_dir() or path.is_symlink() or getattr(path, "is_junction", lambda: False)():
            raise ValueError("Private Windows storage must be a real directory.")
        owner = win32security.GetNamedSecurityInfo(str(path), win32security.SE_FILE_OBJECT,
            win32security.OWNER_SECURITY_INFORMATION).GetSecurityDescriptorOwner()
        if owner != user:
            raise ValueError("Private storage must be owned by the current Windows account.")
    else:
        own_created(path)
    acl = win32security.ACL()
    flags = win32con.OBJECT_INHERIT_ACE | win32con.CONTAINER_INHERIT_ACE
    acl.AddAccessAllowedAceEx(win32security.ACL_REVISION, flags, ntsecuritycon.FILE_ALL_ACCESS, user)
    win32security.SetNamedSecurityInfo(str(path), win32security.SE_FILE_OBJECT,
        win32security.DACL_SECURITY_INFORMATION | win32security.PROTECTED_DACL_SECURITY_INFORMATION,
        None, None, acl, None)

def own_created(path):
    # Elevated tokens can default to a group owner. Only call for new objects.
    win32security.SetNamedSecurityInfo(str(path), win32security.SE_FILE_OBJECT,
        win32security.OWNER_SECURITY_INFORMATION, current_user(), None, None, None)

def validate(path):
    try:
        sd = win32security.GetNamedSecurityInfo(str(path), win32security.SE_FILE_OBJECT,
            win32security.OWNER_SECURITY_INFORMATION | win32security.DACL_SECURITY_INFORMATION)
    except pywintypes.error as exc:
        raise ValueError("Windows IPC credentials are missing or their permissions cannot be verified.") from exc
    user = current_user()
    if sd.GetSecurityDescriptorOwner() != user:
        raise ValueError("IPC credentials must be owned by the current Windows account.")
    acl = sd.GetSecurityDescriptorDacl()
    if acl is None:
        raise ValueError("IPC credentials require a private Windows access list.")
    # OWNER RIGHTS grants access only to this file's owner, checked above.
    allowed = {win32security.ConvertSidToStringSid(user), "S-1-5-18", "S-1-5-32-544", "S-1-3-4"}
    for index in range(acl.GetAceCount()):
        ace = acl.GetAce(index)
        if ace[0][0] != win32security.ACCESS_DENIED_ACE_TYPE:
            if win32security.ConvertSidToStringSid(ace[-1]) not in allowed:
                raise ValueError("IPC credentials grant access to another Windows account.")

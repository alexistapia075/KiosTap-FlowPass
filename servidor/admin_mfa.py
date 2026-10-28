"""Administrator TOTP security boundary. Isolated from business licensing and UI.

TOTP: RFC 6238, SHA-1 30s/6 digits for common authenticator compatibility.
Secret protected by AES-256-GCM. In production MESA_MFA_MASTER_KEY must be
provided separately from DB/backup. Local pilot derives key from TRACK_KEY,
not suitable as an independent key-management boundary.
"""
from __future__ import annotations
import base64
import hashlib
import hmac
import os
import secrets
import struct
import time
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

STEP=30

def encryption_key(track_key:bytes, production:bool=False)->bytes:
    source=os.getenv('MESA_MFA_MASTER_KEY','')
    if source:
        try:
            k=base64.urlsafe_b64decode(source+'='*(-len(source)%4))
        except Exception as exc:
            raise RuntimeError('MESA_MFA_MASTER_KEY no es base64 válido') from exc
        if len(k)!=32:
            raise RuntimeError('MESA_MFA_MASTER_KEY debe contener 32 bytes aleatorios')
        return k
    if production:
        raise RuntimeError('MESA_MFA_MASTER_KEY es obligatorio para producción')
    return hashlib.sha256(b'kios-v043-mfa-pilot-only\x00'+track_key).digest()

def new_secret()->str:
    return base64.b32encode(secrets.token_bytes(20)).decode('ascii').rstrip('=')

def seal(secret:str,key:bytes,user_id:str)->str:
    nonce=secrets.token_bytes(12)
    return base64.urlsafe_b64encode(nonce+AESGCM(key).encrypt(nonce,secret.encode('ascii'),user_id.encode())).decode('ascii')

def unseal(ciphertext:str,key:bytes,user_id:str)->str:
    data=base64.urlsafe_b64decode(ciphertext.encode())
    return AESGCM(key).decrypt(data[:12],data[12:],user_id.encode()).decode('ascii')

def code_for_step(secret:str,step:int)->str:
    raw=base64.b32decode(secret+'='*(-len(secret)%8),casefold=True)
    digest=hmac.new(raw,struct.pack('>Q',step),hashlib.sha1).digest()
    offset=digest[-1]&15
    number=struct.unpack('>I',digest[offset:offset+4])[0]&0x7fffffff
    return f'{number%1000000:06d}'

def validate_and_consume(db,user_id:str,otp:str,key:bytes,at:float|None=None)->bool:
    """Single-use OTP verification; caller owns transaction/connection.
    Concurrent login callers must acquire sqlite BEGIN IMMEDIATE beforehand.
    """
    if not isinstance(otp,str) or len(otp)!=6 or not otp.isascii() or not otp.isdecimal():
        return False
    row=db.execute('SELECT encrypted_secret,last_step FROM platform_mfa WHERE user_id=?',(user_id,)).fetchone()
    if not row:
        return False
    try: secret=unseal(row['encrypted_secret'],key,user_id)
    except Exception:
        return False
    current=int((time.time() if at is None else at)//STEP)
    for step in (current-1,current,current+1):
        if step<=row['last_step']:
            continue
        if hmac.compare_digest(code_for_step(secret,step),otp):
            db.execute('UPDATE platform_mfa SET last_step=? WHERE user_id=? AND last_step<?',
                       (step,user_id,step))
            return True
    return False

def otpauth_uri(secret:str,email:str)->str:
    from urllib.parse import quote
    label='KiosTap Business Control:'+email
    return ('otpauth://totp/'+quote(label,safe='')+'?secret='+secret+
            '&issuer='+quote('KiosTap Business Control')+'&algorithm=SHA1&digits=6&period=30')

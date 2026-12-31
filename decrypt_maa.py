import base64
import re
from cryptography.hazmat.primitives.kdf.pbkdf2 import PBKDF2HMAC
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

PASSWORD = "svlpiadLiPW@MqA9317dHkLLyYup8uhbeEdiv"
SRC = r"d:\PROJECTs\MAAP\prototype1\MAA_Master_Architecture_Encrypted.html"

text = open(SRC, "r", encoding="utf-8").read()
cipher_b64 = re.search(r'MAA_CIPHER="([^"]+)"', text).group(1)
salt_b64 = re.search(r'MAA_SALT="([^"]+)"', text).group(1)
nonce_b64 = re.search(r'MAA_NONCE="([^"]+)"', text).group(1)

key = PBKDF2HMAC(
    algorithm=hashes.SHA256(), length=32,
    salt=base64.b64decode(salt_b64), iterations=310000,
).derive(PASSWORD.encode("utf-8"))

plain = AESGCM(key).decrypt(
    base64.b64decode(nonce_b64),
    base64.b64decode(cipher_b64),
    b"MAA_MASTER_BLUEPRINT_V1",
)

with open(r"d:\PROJECTs\MAAP\prototype1\maa_decrypted.html", "wb") as f:
    f.write(plain)

print("done", len(plain))

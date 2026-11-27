import io
import os
import re
import uuid
import mimetypes
import boto3
from botocore.config import Config
from fastapi import UploadFile
from config import (
    NOMBRE_EMPRESA,
    R2_ACCESS_KEY_ID,
    R2_SECRET_ACCESS_KEY,
    R2_BUCKET_NAME,
    R2_ENDPOINT_URL,
    R2_PUBLIC_URL,
)


def _slug_carpeta_defecto() -> str:
    limpio = re.sub(r"[^a-z0-9]+", "_", (NOMBRE_EMPRESA or "uploads").lower()).strip("_")
    return limpio or "uploads"


def _resolver_extension(filename: str, content_type: str = None) -> str:
    ext = os.path.splitext(filename or "")[1].lower()
    if ext:
        return ext
    if content_type:
        guessed = mimetypes.guess_extension(content_type.split(";")[0].strip())
        if guessed:
            return ".jpg" if guessed == ".jpe" else guessed
    return ""


def _resolver_content_type(filename: str, content_type: str = None, ext: str = "") -> str:
    ct = (content_type or "").split(";")[0].strip().lower()
    if ct and ct != "application/octet-stream":
        return ct
    guessed, _ = mimetypes.guess_type(filename or f"archivo{ext}")
    return guessed or "application/octet-stream"


def obtener_cliente_s3():
    """Inicializa y retorna el cliente S3 validando que el endpoint no esté vacío."""
    endpoint = (os.getenv("R2_ENDPOINT_URL") or R2_ENDPOINT_URL or "").strip()
    access_key = (os.getenv("R2_ACCESS_KEY_ID") or R2_ACCESS_KEY_ID or "").strip()
    secret_key = (os.getenv("R2_SECRET_ACCESS_KEY") or R2_SECRET_ACCESS_KEY or "").strip()

    if not endpoint or not endpoint.startswith("http"):
        raise ValueError("⚠️ R2_ENDPOINT_URL no está configurado correctamente en las variables de entorno o archivo .env.")

    return boto3.client(
        "s3",
        endpoint_url=endpoint,
        aws_access_key_id=access_key,
        aws_secret_access_key=secret_key,
        config=Config(signature_version="s3v4"),
        region_name="auto",
    )


async def subir_archivo_a_nube(file: UploadFile, folder: str = None) -> str:
    """
    Sube un archivo a Cloudflare R2 y retorna su URL pública HTTPS.
    Lanza ValueError si el archivo viene vacío (0 bytes).
    """
    if not file or not file.filename:
        return ""

    s3_client = obtener_cliente_s3()
    bucket_name = (os.getenv("R2_BUCKET_NAME") or R2_BUCKET_NAME or "").strip()
    public_domain = (
        os.getenv("R2_PUBLIC_DOMAIN")
        or os.getenv("R2_PUBLIC_URL")
        or R2_PUBLIC_URL
        or ""
    ).strip()
    endpoint_url = (os.getenv("R2_ENDPOINT_URL") or R2_ENDPOINT_URL or "").strip()

    if not bucket_name:
        raise ValueError("⚠️ R2_BUCKET_NAME no está configurado en las variables de entorno o config.")

    try:
        await file.seek(0)
    except Exception:
        pass

    contenido = await file.read()
    try:
        await file.seek(0)
    except Exception:
        pass

    if not contenido or len(contenido) == 0:
        raise ValueError(f"El archivo '{file.filename}' está vacío (0 bytes); no se subirá a R2.")

    carpeta_base = (folder or os.getenv("R2_FOLDER_PREFIX") or _slug_carpeta_defecto()).strip("/")
    file_extension = _resolver_extension(file.filename, file.content_type)
    content_type_final = _resolver_content_type(file.filename, file.content_type, file_extension)
    unique_filename = f"{carpeta_base}/{uuid.uuid4()}{file_extension}"

    print(f"Subiendo archivo '{file.filename}' ({len(contenido)} bytes, {content_type_final}) a Cloudflare R2 en '{unique_filename}'...")

    try:
        s3_client.upload_fileobj(
            io.BytesIO(contenido),
            bucket_name,
            unique_filename,
            ExtraArgs={"ContentType": content_type_final},
        )

        if public_domain:
            secure_url = f"{public_domain.rstrip('/')}/{unique_filename}"
        else:
            secure_url = f"{endpoint_url.rstrip('/')}/{bucket_name}/{unique_filename}"

        print(f"¡Subida exitosa a R2! URL: {secure_url}")
        return secure_url

    except Exception as e:
        print(f"❌ [ERROR CLOUDFLARE R2 UPLOAD]: {e}")
        raise e
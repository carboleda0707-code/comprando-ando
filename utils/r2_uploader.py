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
    """
    if not file or not file.filename:
        return ""

    try:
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

        carpeta_base = (folder or os.getenv("R2_FOLDER_PREFIX") or _slug_carpeta_defecto()).strip("/")
        file_extension = _resolver_extension(file.filename, file.content_type)
        unique_filename = f"{carpeta_base}/{uuid.uuid4()}{file_extension}"

        contenido = await file.read()
        print(f"Subiendo archivo '{file.filename}' ({len(contenido)} bytes) a Cloudflare R2 en '{unique_filename}'...")

        s3_client.put_object(
            Bucket=bucket_name,
            Key=unique_filename,
            Body=contenido,
            ContentType=file.content_type or "application/octet-stream",
        )

        if public_domain:
            secure_url = f"{public_domain.rstrip('/')}/{unique_filename}"
        else:
            secure_url = f"{endpoint_url.rstrip('/')}/{bucket_name}/{unique_filename}"

        print(f"¡Subida exitosa a R2! URL: {secure_url}")

        await file.seek(0)
        return secure_url

    except Exception as e:
        print(f"❌ [ERROR CLOUDFLARE R2 UPLOAD]: {e}")
        raise e
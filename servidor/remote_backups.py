"""Copia de respaldo fuera del servidor mediante almacenamiento compatible S3.

No devuelve secretos. La validez de la copia remota se comprueba mediante
checksum SHA-256 en metadata, longitud y lectura opcional al restaurar.
"""
from __future__ import annotations
import os
import hashlib
from pathlib import Path


def enabled() -> bool:
    return bool(os.getenv('MESA_BACKUP_S3_BUCKET', '').strip())


def upload_verified(archive: Path, checksum: str) -> dict:
    bucket = os.getenv('MESA_BACKUP_S3_BUCKET', '').strip()
    if not bucket:
        raise RuntimeError('Almacenamiento S3 de respaldos no configurado')
    try:
        import boto3
    except ImportError as exc:
        raise RuntimeError('Falta instalar boto3 para crear respaldos remotos') from exc
    prefix = os.getenv('MESA_BACKUP_S3_PREFIX', 'mesa-lista').strip('/')
    key = '/'.join(filter(None, [prefix, archive.name]))
    options = {}
    if os.getenv('MESA_BACKUP_S3_ENDPOINT'):
        options['endpoint_url'] = os.environ['MESA_BACKUP_S3_ENDPOINT']
    if os.getenv('AWS_DEFAULT_REGION'):
        options['region_name'] = os.environ['AWS_DEFAULT_REGION']
    s3 = boto3.client('s3', **options)
    s3.upload_file(str(archive), bucket, key, ExtraArgs={
        'Metadata': {'sha256': checksum}, 'ContentType': 'application/zip',
    })
    head = s3.head_object(Bucket=bucket, Key=key)
    if head.get('Metadata', {}).get('sha256') != checksum or head.get('ContentLength') != archive.stat().st_size:
        raise RuntimeError('El respaldo remoto no superó la verificación de integridad (HEAD)')
    # No basta con confiar en la metadata que enviamos. Leer el objeto remoto y
    # comparar su contenido para comprobar el respaldo realmente recuperable.
    remote = s3.get_object(Bucket=bucket, Key=key)['Body']
    digest = hashlib.sha256()
    size = 0
    try:
        while chunk := remote.read(1024 * 1024):
            size += len(chunk)
            if size > archive.stat().st_size:
                raise RuntimeError('El objeto remoto es demasiado grande')
            digest.update(chunk)
    finally:
        remote.close()
    if size != archive.stat().st_size or digest.hexdigest() != checksum:
        raise RuntimeError('El respaldo remoto no superó la verificación SHA-256')
    return {'status': 'verificado', 'object_key': key, 'size_bytes': size}

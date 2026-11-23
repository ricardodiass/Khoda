from __future__ import annotations

import io
import warnings

from PIL import Image, ImageOps, UnidentifiedImageError

MAX_RAW_IMAGE_BYTES = 15 * 1024 * 1024
MAX_PRODUCT_IMAGE_BYTES = 10 * 1024 * 1024
MAX_IMAGE_PIXELS = 40_000_000
MAX_IMAGE_DIMENSION = 6000
SUPPORTED_FORMATS = {"JPEG", "PNG", "WEBP"}


def normalize_product_image(content: bytes) -> bytes:
    if not content:
        raise ValueError("O arquivo enviado está vazio.")

    if len(content) > MAX_RAW_IMAGE_BYTES:
        raise ValueError("A imagem original excede o limite de 15 MB.")

    try:
        with warnings.catch_warnings():
            warnings.simplefilter("error", Image.DecompressionBombWarning)

            with Image.open(io.BytesIO(content)) as original:
                if original.format not in SUPPORTED_FORMATS:
                    raise ValueError(
                        "Formato não aceito. Envie JPEG, PNG ou WebP."
                    )

                if getattr(original, "n_frames", 1) > 1:
                    raise ValueError(
                        "Imagens animadas não são aceitas. Envie uma foto estática."
                    )

                width, height = original.size

                if (
                    width <= 0
                    or height <= 0
                    or width * height > MAX_IMAGE_PIXELS
                ):
                    raise ValueError(
                        "A resolução da imagem excede o limite permitido."
                    )

                oriented = ImageOps.exif_transpose(original)
                has_alpha = (
                    "A" in oriented.getbands()
                    or "transparency" in original.info
                )

                normalized = oriented.convert(
                    "RGBA" if has_alpha else "RGB"
                )
                normalized.thumbnail(
                    (MAX_IMAGE_DIMENSION, MAX_IMAGE_DIMENSION),
                    Image.Resampling.LANCZOS,
                )

                output = io.BytesIO()
                normalized.save(
                    output,
                    format="WEBP",
                    quality=88,
                    method=6,
                )
                result = output.getvalue()

    except ValueError:
        raise
    except (
        UnidentifiedImageError,
        OSError,
        Image.DecompressionBombError,
        Image.DecompressionBombWarning,
    ) as error:
        raise ValueError(
            "Não foi possível ler a imagem. Verifique o arquivo enviado."
        ) from error

    if not result:
        raise ValueError("Não foi possível processar a imagem.")

    if len(result) > MAX_PRODUCT_IMAGE_BYTES:
        raise ValueError(
            "A imagem convertida ultrapassou o limite de 10 MB."
        )

    return result

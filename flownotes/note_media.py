from io import BytesIO
from uuid import UUID, uuid4

from fastapi import HTTPException, Request, Response
from nicegui import app, run
from PIL import Image

from .notes import NoteImage
from .storage import InitiativeRepository

_MAX_IMAGE_BYTES = 10 * 1024 * 1024
_MAX_DRAFT_BYTES = 30 * 1024 * 1024
_FORMATS = {'PNG': 'image/png', 'JPEG': 'image/jpeg', 'WEBP': 'image/webp'}

ImageDrafts = dict[str, dict[str, NoteImage]]


def _read_image(content: bytes) -> NoteImage:
    with Image.open(BytesIO(content), formats=list(_FORMATS)) as image:
        if image.width * image.height > 24_000_000:
            raise ValueError('La imagen es demasiado grande. Reduce sus dimensiones y vuelve a pegarla.')
        media_type = _FORMATS[image.format]
        image.verify()
    return NoteImage(media_type, content)


def register_note_media(repository: InitiativeRepository) -> ImageDrafts:
    drafts: ImageDrafts = {}

    @app.post('/notas/borradores/{draft_token}/imagenes')
    async def upload_image(draft_token: UUID, request: Request) -> dict[str, str]:
        draft = drafts.get(draft_token.hex)
        if draft is None:
            raise HTTPException(404, 'Vuelve a abrir la nota para pegar una imagen.')
        content = bytearray()
        async for chunk in request.stream():
            if len(content) + len(chunk) > _MAX_IMAGE_BYTES:
                raise HTTPException(413, 'La imagen pesa más de 10 MB.')
            content.extend(chunk)
        try:
            image = await run.io_bound(_read_image, bytes(content))
        except (OSError, SyntaxError, Image.DecompressionBombError) as error:
            raise HTTPException(415, 'Pega una imagen válida en formato PNG, JPG o WebP.') from error
        except ValueError as error:
            raise HTTPException(422, str(error)) from error
        if drafts.get(draft_token.hex) is not draft:
            raise HTTPException(404, 'Vuelve a abrir la nota para pegar una imagen.')
        if sum(len(item.content) for item in draft.values()) + len(image.content) > _MAX_DRAFT_BYTES:
            raise HTTPException(413, 'Guarda la nota antes de pegar más imágenes.')
        image_id = uuid4().hex
        draft[image_id] = image
        return {'src': f'/notas/imagenes/{image_id}'}

    @app.get('/notas/imagenes/{image_id}')
    async def note_image(image_id: UUID) -> Response:
        image = next((draft[image_id.hex] for draft in drafts.values() if image_id.hex in draft), None)
        if image is None:
            image = await run.io_bound(repository.get_note_image, image_id.hex)
        if image is None:
            raise HTTPException(404)
        return Response(
            content=image.content,
            media_type=image.media_type,
            headers={'Cache-Control': 'no-store', 'X-Content-Type-Options': 'nosniff'},
        )

    return drafts

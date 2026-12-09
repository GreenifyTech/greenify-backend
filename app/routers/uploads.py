"""One door for browser uploads.

The photo used to go straight from the browser to Cloudinary with a key baked
into the bundle; with no key in the build the upload died before it left the
page. The file now comes here and the server does the upload.
"""
from fastapi import APIRouter, Depends, File, HTTPException, UploadFile, status

from app.core.deps import get_current_user
from app.models.user import User
from app.services.cloudinary_service import upload_image

router = APIRouter(prefix="/api/uploads", tags=["Uploads"])


@router.post("/image")
def upload_photo(
    file: UploadFile = File(...),
    user: User = Depends(get_current_user),
):
    try:
        result = upload_image(file, is_admin=bool(user.is_admin))
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))
    except RuntimeError as exc:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail=str(exc))
    return {"url": result["url"], "public_id": result.get("public_id")}

from quart import (  # type: ignore
    Blueprint,
    Response,
    send_from_directory
)

from .utils import (
    VIEWS,
    STATIC,
    ICONS,
    FONTS,
    CSS,
    JS,
    IMAGES,
    AUDIO,
    ASSETS
)

from pathlib import Path


AssetRouter = Blueprint("assets", __name__, template_folder=str(VIEWS), static_folder=str(STATIC))


@AssetRouter.route("/favicon.ico", methods=["GET"])
async def favicon() -> Response:
    """
    Serve the favicon.ico file.
    """
    return await send_from_directory(ICONS, "favicon.ico", mimetype='image/vnd.microsoft.icon')

@AssetRouter.route("/ms_sans_serif.woff2", methods=["GET"])
async def ms_sans_serif() -> Response:
    """
    Serve the MS Sans Serif font file.
    This is used for the pixelated font style in the application.
    """
    return await send_from_directory(FONTS, "ms_sans_serif.woff2", mimetype='font/woff2')



@AssetRouter.route("/ms_sans_serif_bold.woff2", methods=["GET"])
async def ms_sans_serif_bold() -> Response:
    """
    Serve the bold version of the MS Sans Serif font file.
    This is used for the pixelated font style in the application.
    """
    return await send_from_directory(FONTS, "ms_sans_serif_bold.woff2", mimetype='font/woff2')

# Media routes.

@AssetRouter.route("/css", defaults={"filepath": ""}, methods=["GET"])
@AssetRouter.route("/css/<path:filepath>", methods=["GET"])
async def css(filepath: str="") -> Response:
    return await send_from_directory(CSS, filepath)


@AssetRouter.route("/js", defaults={"filepath": ""}, methods=["GET"])
@AssetRouter.route("/js/<path:filepath>", methods=["GET"])
async def js(filepath: str="") -> Response:
    return await send_from_directory(JS, filepath)


@AssetRouter.route("/icons", defaults={"iconpath": ""}, methods=["GET"])
@AssetRouter.route("/icons/<path:iconpath>", methods=["GET"])
async def icons(iconpath: str="") -> Response:
    return await send_from_directory(ICONS, iconpath)


@AssetRouter.route("/images", methods=["GET"])
@AssetRouter.route("/images/<path:imagepath>", methods=["GET"])
async def images(imagepath: str="") -> Response:
    return await send_from_directory(IMAGES, imagepath)


@AssetRouter.route("/audio", methods=["GET"])
@AssetRouter.route("/audio/<path:audiopath>", methods=["GET"])
async def audio(audiopath: str="") -> Response:
    return await send_from_directory(AUDIO, audiopath)


@AssetRouter.route("/assets/", defaults={"assetpath": ""}, methods=["GET"])
@AssetRouter.route("/assets/<path:assetpath>", methods=["GET"])
async def assets(assetpath: str="") -> Response:
    ext = assetpath.split(".")[-1] if "." in assetpath else ""
    
    # Set appropriate MIME type based on file extension
    if ext == "css":
        mime = "text/css"
    elif ext == "wasm":
        mime = "application/wasm"
    elif ext == "pdf":
        mime = "application/pdf"
    else:
        mime = "application/javascript"
    
    return await send_from_directory(ASSETS, assetpath, mimetype=mime)


@AssetRouter.route("/fonts", defaults={"fontpath": ""}, methods=["GET"])
@AssetRouter.route("/fonts/<path:fontpath>", methods=["GET"])
async def fonts(fontpath: str="") -> Response:
    return await send_from_directory(FONTS, fontpath)


@AssetRouter.route("/css/fonts", methods=["GET"])
@AssetRouter.route("/css/fonts/<path:fontfile>", methods=["GET"])
async def fonts_css(fontfile: str = "") -> Response:
    """
    Serve font files from the fonts directory.
    This is used for CSS font-face declarations.
    """
    return await send_from_directory(FONTS, fontfile)

@AssetRouter.route("/doom.wasm", methods=["GET"])
async def doom_wasm() -> Response:
    """
    Serve the Doom WebAssembly module.
    This is used to run the Doom game in the browser.
    """
    return await send_from_directory(ASSETS, "doom.wasm", mimetype='application/wasm')
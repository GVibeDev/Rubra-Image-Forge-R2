from __future__ import annotations

import math
from collections import Counter, deque
from dataclasses import dataclass
from pathlib import Path

import PIL
from PIL import Image, ImageFilter, ImageOps, UnidentifiedImageError

from .gegl_backend import GeglBackendError, bassaura_resize
from .models import TokenConfig


class TokenPipelineError(RuntimeError):
    """Raised when a token cannot be produced safely."""


@dataclass(frozen=True, slots=True)
class TokenAssessment:
    status: str
    confidence: float
    background_rgb: tuple[int, int, int] | None
    border_brightness: float
    border_neutral_ratio: float
    palette_coverage: float
    warning: str = ""

    def background_text(self) -> str:
        if self.background_rgb is None:
            return ""
        return ",".join(str(value) for value in self.background_rgb)


@dataclass(slots=True)
class TokenProcessResult:
    image: Image.Image
    input_dimensions: tuple[int, int]
    output_dimensions: tuple[int, int]
    preset: str
    background_mode_used: str
    transparent_pixel_count: int
    transparent_percent: float
    semi_transparent_pixel_count: int
    resize_engine: str
    resize_engine_path: str
    resize_engine_version: str
    warning: str = ""


def validate_token_config(config: TokenConfig) -> TokenConfig:
    cfg = config.normalized()
    if cfg.preset != "bassaura":
        raise TokenPipelineError(f"Preset token non supportato: {cfg.preset}")
    if cfg.resize_backend not in {"auto", "gegl", "lanczos"}:
        raise TokenPipelineError(
            f"Motore resize non supportato: {cfg.resize_backend}. "
            "Usa auto, gegl o lanczos."
        )
    if not 32 <= cfg.output_size <= 2048:
        raise TokenPipelineError("La dimensione token deve essere compresa tra 32 e 2048 pixel.")
    if cfg.background_mode not in {"auto_border", "auto_white", "preserve_alpha"}:
        raise TokenPipelineError(f"Modalità sfondo non supportata: {cfg.background_mode}")
    if not 0 <= cfg.white_threshold <= 255:
        raise TokenPipelineError("La soglia bianco deve essere compresa tra 0 e 255.")
    if not 0 <= cfg.neutral_tolerance <= 255:
        raise TokenPipelineError("La tolleranza neutra deve essere compresa tra 0 e 255.")
    if not 1 <= cfg.background_distance <= 255:
        raise TokenPipelineError("La distanza sfondo deve essere compresa tra 1 e 255.")
    if not 0 <= cfg.feather_radius <= 8:
        raise TokenPipelineError("Il feather deve essere compreso tra 0 e 8 pixel.")
    if not 0 <= cfg.defringe_strength <= 100:
        raise TokenPipelineError("La decontaminazione bordo deve essere compresa tra 0 e 100.")
    if not 5 <= cfg.gegl_timeout_seconds <= 600:
        raise TokenPipelineError("Il timeout GEGL deve essere compreso tra 5 e 600 secondi.")
    return cfg


def assess_token_candidate(path: Path, config: TokenConfig) -> TokenAssessment:
    cfg = validate_token_config(config)
    try:
        with Image.open(path) as source:
            source.load()
            rgba = source.convert("RGBA")
    except (OSError, ValueError, UnidentifiedImageError) as exc:
        raise TokenPipelineError(f"Impossibile valutare l'immagine: {exc}") from exc

    if rgba.getchannel("A").getextrema()[0] < 255:
        return TokenAssessment(
            status="already_transparent",
            confidence=1.0,
            background_rgb=None,
            border_brightness=0.0,
            border_neutral_ratio=0.0,
            palette_coverage=1.0,
            warning="Il sorgente contiene già trasparenza reale: l'alpha sarà preservato.",
        )

    preview = ImageOps.contain(rgba, (192, 192), Image.Resampling.LANCZOS)
    palette, palette_coverage, border_values = _border_palette(preview)
    if not border_values:
        return TokenAssessment(
            status="ambiguous",
            confidence=0.0,
            background_rgb=None,
            border_brightness=0.0,
            border_neutral_ratio=0.0,
            palette_coverage=0.0,
            warning="Il bordo non contiene campioni sufficienti per stimare lo sfondo.",
        )

    brightness_values = [sum(color) / 3.0 for color in border_values]
    neutral_count = sum(
        1
        for color in border_values
        if max(color) - min(color) <= cfg.neutral_tolerance
        and sum(color) / 3.0 >= cfg.white_threshold
    )
    border_brightness = sum(brightness_values) / len(brightness_values)
    neutral_ratio = neutral_count / len(border_values)
    background = _median_color(palette or border_values)

    if neutral_ratio >= 0.75:
        confidence = min(1.0, 0.65 + neutral_ratio * 0.35)
        return TokenAssessment(
            status="bright_neutral",
            confidence=confidence,
            background_rgb=background,
            border_brightness=border_brightness,
            border_neutral_ratio=neutral_ratio,
            palette_coverage=palette_coverage,
            warning="Sfondo chiaro o checkerboard chiaro rilevato sul bordo.",
        )

    if palette_coverage >= 0.82:
        confidence = min(0.95, 0.55 + palette_coverage * 0.4)
        return TokenAssessment(
            status="uniform_border",
            confidence=confidence,
            background_rgb=background,
            border_brightness=border_brightness,
            border_neutral_ratio=neutral_ratio,
            palette_coverage=palette_coverage,
            warning=(
                "Sfondo uniforme stimato dai bordi. Verificare l'anteprima quando il soggetto tocca il bordo."
            ),
        )

    return TokenAssessment(
        status="ambiguous",
        confidence=max(0.0, min(0.79, palette_coverage)),
        background_rgb=background,
        border_brightness=border_brightness,
        border_neutral_ratio=neutral_ratio,
        palette_coverage=palette_coverage,
        warning=(
            "Sfondo ambiguo: la rimozione automatica può richiedere una soglia diversa o un'immagine già scontornata."
        ),
    )


def _lanczos_resize(source: Image.Image, output_size: int) -> Image.Image:
    """Aspect-fit resize with Pillow Lanczos and transparent centering."""
    width, height = source.size
    if width <= 0 or height <= 0:
        raise TokenPipelineError("Dimensioni sorgente non valide per il fallback Lanczos.")
    scale = min(output_size / width, output_size / height)
    target_width = max(1, min(output_size, round(width * scale)))
    target_height = max(1, min(output_size, round(height * scale)))
    resized = source.resize(
        (target_width, target_height),
        resample=Image.Resampling.LANCZOS,
        reducing_gap=3.0,
    )
    canvas = Image.new("RGBA", (output_size, output_size), (0, 0, 0, 0))
    offset = ((output_size - target_width) // 2, (output_size - target_height) // 2)
    canvas.alpha_composite(resized, offset)
    return canvas


def _resize_token(
    path: Path,
    source_rgba: Image.Image,
    input_dimensions: tuple[int, int],
    cfg: TokenConfig,
) -> tuple[Image.Image, str, str, str, str]:
    """
    Return image, engine label, engine path, engine version and warning.

    auto: prefer GEGL LoHalo, but fall back explicitly to Pillow Lanczos.
    gegl: strict; failure blocks the conversion.
    lanczos: never probes GEGL.
    """
    if cfg.resize_backend == "lanczos":
        return (
            _lanczos_resize(source_rgba, cfg.output_size),
            "Pillow Lanczos",
            "",
            getattr(PIL, "__version__", ""),
            "Fallback Lanczos selezionato manualmente: il resize non usa GEGL LoHalo.",
        )

    try:
        token, probe = bassaura_resize(
            path,
            source_size=input_dimensions,
            output_size=cfg.output_size,
            configured_path=cfg.gegl_path,
            timeout_seconds=cfg.gegl_timeout_seconds,
        )
        return (
            token,
            "GEGL LoHalo",
            str(probe.executable),
            probe.version,
            "",
        )
    except GeglBackendError as exc:
        if cfg.resize_backend == "gegl":
            raise TokenPipelineError(str(exc)) from exc
        return (
            _lanczos_resize(source_rgba, cfg.output_size),
            "Pillow Lanczos",
            "",
            getattr(PIL, "__version__", ""),
            "GEGL LoHalo non disponibile; usato fallback Pillow Lanczos. "
            f"Diagnostica GEGL: {exc}",
        )


def process_token_image(path: Path, config: TokenConfig) -> TokenProcessResult:
    cfg = validate_token_config(config)
    try:
        with Image.open(path) as source:
            source.load()
            input_dimensions = source.size
            source_rgba = source.convert("RGBA")
            source_had_alpha = source_rgba.getchannel("A").getextrema()[0] < 255
    except (OSError, ValueError, UnidentifiedImageError) as exc:
        raise TokenPipelineError(f"Impossibile aprire il sorgente: {exc}") from exc

    token, engine, engine_path, engine_version, resize_warning = _resize_token(
        path,
        source_rgba,
        input_dimensions,
        cfg,
    )

    warnings: list[str] = []
    if resize_warning:
        warnings.append(resize_warning)

    if source_had_alpha and cfg.preserve_existing_alpha:
        processed = token
        mode_used = "preserve_existing_alpha"
    elif cfg.background_mode == "preserve_alpha":
        processed = token
        mode_used = "preserve_alpha"
        if not source_had_alpha:
            warnings.append(
                "Il sorgente è opaco e la modalità preserve_alpha non rimuove lo sfondo."
            )
    else:
        processed, mode_used, removal_warning = _remove_background(token, cfg)
        if removal_warning:
            warnings.append(removal_warning)

    alpha = processed.getchannel("A")
    histogram = alpha.histogram()
    transparent = histogram[0]
    opaque = histogram[255]
    total = processed.width * processed.height
    semi = total - transparent - opaque
    transparent_percent = (transparent / total) * 100.0 if total else 0.0

    if cfg.require_transparency and transparent == 0:
        raise TokenPipelineError(
            "La pipeline Token non ha prodotto pixel con alpha 0. "
            "Regolare la modalità o le soglie dello sfondo."
        )

    return TokenProcessResult(
        image=processed,
        input_dimensions=input_dimensions,
        output_dimensions=processed.size,
        preset="BassAura" if engine == "GEGL LoHalo" else "Lanczos fallback",
        background_mode_used=mode_used,
        transparent_pixel_count=transparent,
        transparent_percent=transparent_percent,
        semi_transparent_pixel_count=semi,
        resize_engine=engine,
        resize_engine_path=engine_path,
        resize_engine_version=engine_version,
        warning=" ".join(warnings),
    )

def save_token_webp(
    result: TokenProcessResult,
    destination: Path,
    *,
    quality: int,
    lossless: bool,
    method: int,
    metadata_policy: str = "strip",
) -> None:
    destination.parent.mkdir(parents=True, exist_ok=True)
    options: dict[str, object] = {
        "format": "WEBP",
        "quality": int(quality),
        "lossless": bool(lossless),
        "method": int(method),
        "exact": True,
    }
    # Token assets deliberately strip metadata by default. Pillow cannot safely
    # preserve every source metadata block after a pixel transform.
    if metadata_policy == "preserve":
        options["icc_profile"] = result.image.info.get("icc_profile")
        options["exif"] = result.image.info.get("exif")
    result.image.save(destination, **{key: value for key, value in options.items() if value is not None})


def checkerboard_preview(image: Image.Image, size: tuple[int, int] = (320, 320)) -> Image.Image:
    preview = ImageOps.contain(image.convert("RGBA"), size, Image.Resampling.LANCZOS)
    width, height = size
    tile = 16
    canvas = Image.new("RGBA", size, (238, 238, 238, 255))
    pixels = canvas.load()
    for y in range(height):
        for x in range(width):
            shade = 222 if ((x // tile) + (y // tile)) % 2 else 244
            pixels[x, y] = (shade, shade, shade, 255)
    offset = ((width - preview.width) // 2, (height - preview.height) // 2)
    canvas.alpha_composite(preview, offset)
    return canvas.convert("RGB")


def _remove_background(image: Image.Image, config: TokenConfig) -> tuple[Image.Image, str, str]:
    width, height = image.size
    pixels = list(_flat_data(image))
    palette, coverage, _border_values = _border_palette(image)
    if not palette:
        palette = [(255, 255, 255)]

    candidates = bytearray(width * height)
    for index, (red, green, blue, alpha) in enumerate(pixels):
        if alpha == 0:
            candidates[index] = 1
            continue
        if config.background_mode == "auto_white":
            brightness = (red + green + blue) / 3.0
            chroma = max(red, green, blue) - min(red, green, blue)
            is_background = (
                brightness >= config.white_threshold
                and chroma <= config.neutral_tolerance
            )
        else:
            is_background = min(
                _color_distance((red, green, blue), candidate)
                for candidate in palette
            ) <= config.background_distance
        candidates[index] = 1 if is_background else 0

    connected = _flood_from_border(candidates, width, height)
    removed_count = sum(connected)
    if removed_count == 0:
        return image, config.background_mode, "Nessun pixel di sfondo collegato al bordo è stato rimosso."

    mask_bytes = _boundary_aware_alpha(
        pixels,
        connected,
        width,
        height,
        palette,
        hard_distance=config.background_distance,
        soft_distance=min(180, config.background_distance + 72),
    )
    mask = Image.frombytes("L", (width, height), mask_bytes)
    if config.feather_radius > 0:
        mask = mask.filter(ImageFilter.GaussianBlur(config.feather_radius))
        mask = mask.point(lambda value: 0 if value < 4 else 255 if value > 251 else value)

    original_alpha = image.getchannel("A")
    generated_alpha = bytes(
        (mask_value * source_alpha) // 255
        for mask_value, source_alpha in zip(_flat_data(mask), _flat_data(original_alpha))
    )
    alpha = Image.frombytes("L", (width, height), generated_alpha)
    background = _median_color(palette)
    result = _dematte_edges(image, alpha, background, config.defringe_strength)

    warning = ""
    removed_percent = (removed_count / (width * height)) * 100.0
    if removed_percent < 2.0:
        warning = "È stato rimosso meno del 2% del canvas: verificare che lo sfondo sia stato riconosciuto."
    elif coverage < 0.65 and config.background_mode == "auto_border":
        warning = "Il bordo contiene colori eterogenei: controllare l'anteprima del token."
    return result, config.background_mode, warning


def _boundary_aware_alpha(
    pixels: list[tuple[int, int, int, int]],
    connected: bytearray,
    width: int,
    height: int,
    palette: list[tuple[int, int, int]],
    *,
    hard_distance: float,
    soft_distance: float,
) -> bytes:
    alpha = bytearray(0 if value else 255 for value in connected)
    if soft_distance <= hard_distance:
        return bytes(alpha)

    # Only soften foreground pixels that touch the extracted background. This
    # removes white/checkerboard fringing without erasing enclosed white details.
    boundary: set[int] = set()
    for index, value in enumerate(connected):
        if not value:
            continue
        x = index % width
        y = index // width
        for neighbour in (
            index - 1 if x else -1,
            index + 1 if x + 1 < width else -1,
            index - width if y else -1,
            index + width if y + 1 < height else -1,
        ):
            if neighbour >= 0 and not connected[neighbour]:
                boundary.add(neighbour)

    # A second ring catches antialiased pixels one step beyond the hard edge.
    expanded = set(boundary)
    for index in tuple(boundary):
        x = index % width
        y = index // width
        for neighbour in (
            index - 1 if x else -1,
            index + 1 if x + 1 < width else -1,
            index - width if y else -1,
            index + width if y + 1 < height else -1,
        ):
            if neighbour >= 0 and not connected[neighbour]:
                expanded.add(neighbour)

    span = soft_distance - hard_distance
    for index in expanded:
        red, green, blue, _source_alpha = pixels[index]
        distance = min(
            _color_distance((red, green, blue), background)
            for background in palette
        )
        if distance >= soft_distance:
            continue
        factor = max(0.0, min(1.0, (distance - hard_distance) / span))
        alpha[index] = min(alpha[index], round(255 * factor))
    return bytes(alpha)


def _flood_from_border(candidates: bytearray, width: int, height: int) -> bytearray:
    connected = bytearray(width * height)
    queue: deque[int] = deque()

    def add(index: int) -> None:
        if candidates[index] and not connected[index]:
            connected[index] = 1
            queue.append(index)

    for x in range(width):
        add(x)
        add((height - 1) * width + x)
    for y in range(height):
        add(y * width)
        add(y * width + width - 1)

    while queue:
        index = queue.popleft()
        x = index % width
        y = index // width
        if x:
            add(index - 1)
        if x + 1 < width:
            add(index + 1)
        if y:
            add(index - width)
        if y + 1 < height:
            add(index + width)
    return connected


def _dematte_edges(
    image: Image.Image,
    alpha: Image.Image,
    background: tuple[int, int, int],
    strength_percent: int,
) -> Image.Image:
    strength = strength_percent / 100.0
    source_pixels = list(_flat_data(image.convert("RGBA")))
    alpha_values = list(_flat_data(alpha))
    output: list[tuple[int, int, int, int]] = []

    for (red, green, blue, _old_alpha), new_alpha in zip(source_pixels, alpha_values):
        if new_alpha <= 0:
            output.append((0, 0, 0, 0))
            continue
        if new_alpha >= 255 or strength <= 0:
            output.append((red, green, blue, new_alpha))
            continue

        fraction = max(new_alpha / 255.0, 0.02)
        corrected: list[int] = []
        for channel, matte in zip((red, green, blue), background):
            dematted = (channel - matte * (1.0 - fraction)) / fraction
            mixed = channel * (1.0 - strength) + max(0.0, min(255.0, dematted)) * strength
            corrected.append(round(max(0.0, min(255.0, mixed))))
        output.append((corrected[0], corrected[1], corrected[2], new_alpha))

    result = Image.new("RGBA", image.size)
    result.putdata(output)
    return result


def _border_palette(
    image: Image.Image,
    *,
    maximum_colors: int = 8,
    quantization: int = 8,
) -> tuple[list[tuple[int, int, int]], float, list[tuple[int, int, int]]]:
    rgba = image.convert("RGBA")
    width, height = rgba.size
    border = max(1, min(width, height) // 32)
    pixels = rgba.load()
    values: list[tuple[int, int, int]] = []

    for y in range(height):
        for x in range(border):
            red, green, blue, alpha = pixels[x, y]
            if alpha:
                values.append((red, green, blue))
        for x in range(max(border, width - border), width):
            red, green, blue, alpha = pixels[x, y]
            if alpha:
                values.append((red, green, blue))
    for x in range(border, max(border, width - border)):
        for y in range(border):
            red, green, blue, alpha = pixels[x, y]
            if alpha:
                values.append((red, green, blue))
        for y in range(max(border, height - border), height):
            red, green, blue, alpha = pixels[x, y]
            if alpha:
                values.append((red, green, blue))

    if not values:
        return [], 0.0, []

    def quantize(color: tuple[int, int, int]) -> tuple[int, int, int]:
        return tuple(
            min(255, (channel // quantization) * quantization + quantization // 2)
            for channel in color
        )

    counts = Counter(quantize(color) for color in values)
    selected: list[tuple[int, int, int]] = []
    covered = 0
    total = len(values)
    for color, count in counts.most_common(maximum_colors):
        selected.append(color)
        covered += count
        if covered / total >= 0.94:
            break
    return selected, covered / total, values


def _median_color(colors: list[tuple[int, int, int]]) -> tuple[int, int, int]:
    if not colors:
        return (255, 255, 255)
    channels = [sorted(color[index] for color in colors) for index in range(3)]
    middle = len(colors) // 2
    return tuple(channel[middle] for channel in channels)  # type: ignore[return-value]


def _flat_data(image: Image.Image):
    getter = getattr(image, "get_flattened_data", None)
    if getter is not None:
        return getter()
    return image.getdata()


def _color_distance(left: tuple[int, int, int], right: tuple[int, int, int]) -> float:
    return math.sqrt(sum((a - b) ** 2 for a, b in zip(left, right)))

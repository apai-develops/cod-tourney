"""Clean FastAPI backend for extracting numbers from game screenshots using template matching + OCR."""

import json
import logging
from pathlib import Path
from typing import Dict, Optional

import cv2
import numpy as np
import pytesseract
from fastapi import FastAPI, File, HTTPException, UploadFile
from PIL import Image

# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

app = FastAPI(title="Game Screenshot Number Extractor", version="1.0.0")

# Template directory
TEMPLATES_DIR = Path("templates")
CAPTURES_DIR = Path("captures")

# Per-element crop boxes, relative to screen size (shared with tools/tune_crops.py).
CROPS_PATH = Path(__file__).resolve().parent / "crops.json"


def load_crop_boxes(width: int, height: int) -> Dict[str, Dict[str, int]]:
    """Scale crops.json fractions to the given screen size.

    Returns {element: {x, y, w, h}} in pixels so the backend and the tuner
    agree on where each category's numbers live at any resolution.
    """
    data = json.loads(CROPS_PATH.read_text())
    return {
        name: {
            "x": round(b["x_frac"] * width),
            "y": round(b["y_frac"] * height),
            "w": round(b["w_frac"] * width),
            "h": round(b["h_frac"] * height),
        }
        for name, b in data["elements"].items()
    }


def load_templates() -> Dict[str, np.ndarray]:
    """Load template images from the templates directory."""
    templates = {}

    template_files = {
        "teams": "teams.png",
        "players_left": "players_left.png",
        "kills": "kills.png",
    }

    for template_name, filename in template_files.items():
        template_path = TEMPLATES_DIR / filename

        if not template_path.exists():
            logger.warning(f"Template not found: {template_path}")
            continue

        # Load template in grayscale
        template = cv2.imread(str(template_path), cv2.IMREAD_GRAYSCALE)

        if template is None:
            logger.error(f"Failed to load template: {template_path}")
            continue

        templates[template_name] = template
        logger.info(f"Loaded template: {template_name} ({template.shape})")

    return templates


def find_icon_location(
    screenshot_gray: np.ndarray,
    template: np.ndarray,
    threshold: float = 0.6
) -> Optional[tuple]:
    """
    Find an icon in the screenshot using template matching.

    Args:
        screenshot_gray: Grayscale screenshot image
        template: Template image to match
        threshold: Minimum match confidence (0-1)

    Returns:
        Tuple of (x, y) coordinates if found, None otherwise
    """
    # Perform template matching
    result = cv2.matchTemplate(screenshot_gray, template, cv2.TM_CCOEFF_NORMED)

    # Find the best match
    _, max_val, _, max_loc = cv2.minMaxLoc(result)

    logger.info(f"Template match confidence: {max_val:.4f} at {max_loc}")

    # Check if match meets threshold
    if max_val < threshold:
        logger.warning(f"Match confidence {max_val:.4f} below threshold {threshold}")
        return None

    return max_loc


def crop_region_below_icon(
    screenshot: np.ndarray,
    icon_loc: tuple,
    icon_size: int = 30,
    # Measured on captures/screenshot.png (516x216): the number row ends
    # ~56px below the icon top (icon 84-111, numbers 118-140), so a 50px
    # window sliced the digits off. 65px keeps icon + numbers in frame.
    crop_height: int = 65,
    crop_width: int = 60
) -> Optional[np.ndarray]:
    """
    Crop the region below an icon where numbers typically appear.

    Args:
        screenshot: Full screenshot image
        icon_loc: (x, y) coordinates of the icon
        icon_size: Size of the icon (to skip over it)
        crop_height: Height of the region to crop below the icon
        crop_width: Width of the region to crop

    Returns:
        Cropped region or None if invalid
    """
    x, y = icon_loc
    height, width = screenshot.shape[:2]

    # Calculate crop boundaries
    y_start = y + icon_size  # Start below the icon
    y_end = min(y_start + crop_height, height)
    x_start = max(0, x)
    x_end = min(x + crop_width, width)

    # Validate coordinates
    if y_start >= height or y_start >= y_end or x_start >= x_end:
        logger.warning(f"Invalid crop region: ({x_start}, {y_start}) to ({x_end}, {y_end})")
        return None

    # Crop the region
    cropped = screenshot[y_start:y_end, x_start:x_end]

    if cropped.size == 0:
        logger.warning("Empty cropped region")
        return None

    return cropped


def extract_number_from_region(
    region: np.ndarray,
    save_debug: bool = True,
    debug_name: str = "debug"
) -> Optional[int]:
    """
    Extract a number from a cropped region using OCR.

    Args:
        region: Cropped image region containing the number
        save_debug: Whether to save the cropped region for debugging
        debug_name: Name for the debug file

    Returns:
        Extracted number as int, or None if extraction failed
    """
    # Save debug image if requested
    if save_debug:
        CAPTURES_DIR.mkdir(exist_ok=True)
        debug_path = CAPTURES_DIR / f"{debug_name}.png"
        cv2.imwrite(str(debug_path), region)
        logger.info(f"Saved debug region: {debug_path}")

    # Convert to PIL Image for pytesseract
    pil_image = Image.fromarray(region)

    # Run OCR with digit-only whitelist
    # psm 7 = treat the image as a single text line
    custom_config = r'--psm 7 -c tessedit_char_whitelist=0123456789'

    try:
        number_text = pytesseract.image_to_string(pil_image, config=custom_config).strip()
        logger.info(f"OCR result: '{number_text}'")

        # Try to convert to integer
        if number_text.isdigit():
            number = int(number_text)
            logger.info(f"Extracted number: {number}")
            return number
        else:
            logger.warning(f"No valid number extracted: '{number_text}'")
            return None

    except Exception as e:
        logger.error(f"OCR failed: {e}")
        return None


@app.post("/extract")
async def extract_numbers(file: UploadFile = File(...)):
    """
    Extract numbers from game screenshots using template matching + OCR.

    This endpoint:
    1. Reads the uploaded screenshot
    2. Loads template icons (teams, players_left, kills)
    3. Finds each icon using OpenCV template matching
    4. Crops the region below each icon where numbers appear
    5. Runs OCR on the cropped regions to extract the numbers
    6. Returns the extracted numbers

    Args:
        file: Uploaded screenshot image

    Returns:
        JSON with extracted numbers for each template
    """
    if not file.filename:
        raise HTTPException(status_code=400, detail="No filename provided")

    try:
        # Read the uploaded file
        contents = await file.read()

        # Decode the image
        nparr = np.frombuffer(contents, np.uint8)
        screenshot = cv2.imdecode(nparr, cv2.IMREAD_COLOR)

        if screenshot is None:
            raise HTTPException(status_code=400, detail="Invalid image data")

        logger.info(f"Processing screenshot: {file.filename} ({screenshot.shape})")

        # Convert to grayscale for template matching
        screenshot_gray = cv2.cvtColor(screenshot, cv2.COLOR_BGR2GRAY)

        # Load templates
        templates = load_templates()

        if not templates:
            raise HTTPException(status_code=500, detail="No templates loaded")

        # Extract numbers from each template
        extracted_numbers = {}

        for template_name, template in templates.items():
            logger.info(f"Processing template: {template_name}")

            # Find the icon location
            icon_loc = find_icon_location(screenshot_gray, template)

            if icon_loc is None:
                logger.warning(f"Icon not found: {template_name}")
                extracted_numbers[template_name] = None
                continue

            logger.info(f"Found {template_name} at {icon_loc}")

            # Crop the region below the icon
            cropped_region = crop_region_below_icon(screenshot_gray, icon_loc)

            if cropped_region is None:
                logger.warning(f"Failed to crop region for {template_name}")
                extracted_numbers[template_name] = None
                continue

            # Extract number from the cropped region
            number = extract_number_from_region(
                cropped_region,
                save_debug=True,
                debug_name=f"{template_name}_cropped"
            )

            extracted_numbers[template_name] = number

        # Return the results
        response = {
            "status": "success",
            "filename": file.filename,
            "extracted_numbers": extracted_numbers,
        }

        logger.info(f"Extraction complete: {extracted_numbers}")

        return response

    except HTTPException:
        raise
    except Exception as e:
        logger.exception(f"Unexpected error: {e}")
        raise HTTPException(status_code=500, detail=f"Extraction failed: {str(e)}")


@app.get("/health")
async def health_check():
    """Health check endpoint."""
    return {"status": "healthy"}


if __name__ == "__main__":
    import uvicorn

    logger.info("Starting Game Screenshot Number Extractor backend...")
    logger.info(f"Templates directory: {TEMPLATES_DIR.absolute()}")
    logger.info(f"Captures directory: {CAPTURES_DIR.absolute()}")

    uvicorn.run(app, host="0.0.0.0", port=8000)
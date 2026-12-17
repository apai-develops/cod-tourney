"""FastAPI backend for extracting numbers from game screenshots using template matching."""

import logging
from pathlib import Path

import cv2
import numpy as np
import pytesseract
from fastapi import FastAPI, File, HTTPException, UploadFile
from PIL import Image

# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# Create FastAPI app
app = FastAPI()

# Storage directories
CAPTURES_DIR = Path("captures")
CAPTURES_DIR.mkdir(exist_ok=True)

TEMPLATES_DIR = Path("templates")
TEMPLATES_DIR.mkdir(exist_ok=True)


@app.post("/extract")
async def extract_numbers(file: UploadFile = File(...)):
    """
    Extract numbers from game screenshots using template matching.

    This endpoint:
    1. Finds 3 icons (teams, players_left, kills) using OpenCV template matching
    2. Crops the region below each icon where numbers appear
    3. Runs OCR on those cropped regions to extract the numbers
    4. Returns the extracted numbers
    """
    if not file.filename:
        raise HTTPException(status_code=400, detail="No filename provided")

    try:
        # Read the uploaded file
        contents = await file.read()

        # Save the uploaded screenshot
        screenshot_path = CAPTURES_DIR / file.filename
        screenshot_path.write_bytes(contents)
        logger.info(f"Saved screenshot to {screenshot_path}")

        # Decode the image using OpenCV
        nparr = np.frombuffer(contents, np.uint8)
        screenshot = cv2.imdecode(nparr, cv2.IMREAD_COLOR)

        if screenshot is None:
            raise HTTPException(status_code=400, detail="Invalid image data")

        # Template names to search for
        template_names = ["teams", "players_left", "kills"]
        extracted_numbers = {}

        for template_name in template_names:
            template_path = TEMPLATES_DIR / f"{template_name}.png"

            if not template_path.exists():
                logger.warning(f"Template not found: {template_path}")
                extracted_numbers[template_name] = None
                continue

            # Load the template image
            template = cv2.imread(str(template_path), cv2.IMREAD_GRAYSCALE)
            if template is None:
                logger.error(f"Failed to load template: {template_path}")
                extracted_numbers[template_name] = None
                continue

            # Convert screenshot to grayscale for template matching
            gray = cv2.cvtColor(screenshot, cv2.COLOR_BGR2GRAY)

            # Perform template matching
            result = cv2.matchTemplate(gray, template, cv2.TM_CCOEFF_NORMED)
            min_val, max_val, min_loc, max_loc = cv2.minMaxLoc(result)

            logger.info(f"Template matching for {template_name}: max_val={max_val:.4f} at {max_loc}")

            # Get template dimensions
            template_height, template_width = template.shape

            # Crop the region below the icon (adjust these values as needed)
            # The numbers typically appear below the icon, so we crop that area
            offset_y = 10  # pixels below the icon
            crop_height = 50  # height of the region to crop

            y_start = max_loc[1] + template_height + offset_y
            y_end = y_start + crop_height
            x_start = max_loc[0]
            x_end = x_start + template_width

            # Ensure coordinates are within image bounds
            height, width = screenshot.shape[:2]
            y_start = max(0, y_start)
            y_end = min(height, y_end)
            x_start = max(0, x_start)
            x_end = min(width, x_end)

            # Crop the region
            cropped = screenshot[y_start:y_end, x_start:x_end]

            if cropped.size == 0:
                logger.warning(f"Empty cropped region for {template_name}")
                extracted_numbers[template_name] = None
                continue

            # Save the cropped region for OCR
            cropped_path = CAPTURES_DIR / f"cropped_{template_name}.png"
            cv2.imwrite(str(cropped_path), cropped)

            # Convert to PIL Image for pytesseract
            pil_image = Image.open(cropped_path)

            # Run OCR with digit-only whitelist
            ocr_config = '--psm 7 -c tessedit_char_whitelist=0123456789'
            number = pytesseract.image_to_string(pil_image, config=ocr_config).strip()

            logger.info(f"OCR result for {template_name}: '{number}'")

            if number:
                extracted_numbers[template_name] = number
            else:
                extracted_numbers[template_name] = None
                logger.warning(f"No number extracted for {template_name}")

        # Return the extracted numbers
        return {
            "status": "success",
            "filename": file.filename,
            "numbers": extracted_numbers,
            "formatted": f"teams: {extracted_numbers.get('teams', 'N/A')}, "
                        f"players_left: {extracted_numbers.get('players_left', 'N/A')}, "
                        f"kills: {extracted_numbers.get('kills', 'N/A')}"
        }

    except Exception as e:
        logger.exception(f"Failed to extract numbers: {str(e)}")
        raise HTTPException(status_code=500, detail=f"Failed to extract numbers: {str(e)}")


@app.get("/health")
async def health_check():
    """Health check endpoint."""
    return {"status": "healthy"}


if __name__ == "__main__":
    import uvicorn

    logger.info("Starting Game Screenshot Number Extractor backend...")
    logger.info(f"Captures directory: {CAPTURES_DIR.absolute()}")
    logger.info(f"Templates directory: {TEMPLATES_DIR.absolute()}")

    uvicorn.run(app, host="0.0.0.0", port=8000)
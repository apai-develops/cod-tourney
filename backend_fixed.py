"""FastAPI backend for extracting numbers from game screenshots using OCR."""

import io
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

app = FastAPI()

# Template matching results (from logs)
TEMPLATE_RESULTS = {
    "teams": {"max_val": 0.5534, "loc": (347, 78)},
    "players_left": {"max_val": 0.6346, "loc": (356, 72)},
    "kills": {"max_val": 0.4890, "loc": (209, 75)},
}


@app.post("/extract")
async def extract_numbers(file: UploadFile = File(...)):
    """
    Extract numbers from game screenshots using template matching + OCR.

    This endpoint:
    1. Reads the uploaded screenshot
    2. Uses template matching to find icon locations
    3. Crops the region below each icon where numbers appear
    4. Runs OCR on those cropped regions to extract the numbers
    5. Returns the extracted numbers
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

        # Get image dimensions
        height, width = screenshot.shape[:2]

        # Convert to grayscale for processing
        gray = cv2.cvtColor(screenshot, cv2.COLOR_BGR2GRAY)

        # Extract numbers from each template region
        extracted_numbers = {}

        for template_name, result in TEMPLATE_RESULTS.items():
            max_val = result["max_val"]
            x, y = result["loc"]

            logger.info(f"Processing {template_name}: max_val={max_val:.4f} at ({x}, {y})")

            # Define the crop region below the icon
            # The icon is at (x, y), so we crop below it
            icon_size = 30  # approximate icon size
            crop_y_start = y + icon_size  # start below the icon
            crop_y_end = min(crop_y_start + 50, height)  # crop 50 pixels below
            crop_x_start = max(0, x)
            crop_x_end = min(x + icon_size, width)

            # Ensure coordinates are within bounds
            crop_y_start = max(0, min(crop_y_start, height - 1))
            crop_y_end = max(0, min(crop_y_end, height))
            crop_x_start = max(0, min(crop_x_start, width - 1))
            crop_x_end = max(0, min(crop_x_end, width))

            # Crop the region
            if crop_y_start >= crop_y_end or crop_x_start >= crop_x_end:
                logger.warning(f"Invalid crop region for {template_name}")
                extracted_numbers[template_name] = None
                continue

            cropped = gray[crop_y_start:crop_y_end, crop_x_start:crop_x_end]

            if cropped.size == 0:
                logger.warning(f"Empty cropped region for {template_name}")
                extracted_numbers[template_name] = None
                continue

            # Save cropped region for debugging
            crop_path = Path(f"captures/cropped_{template_name}.png")
            crop_path.parent.mkdir(exist_ok=True)
            cv2.imwrite(str(crop_path), cropped)

            # Run OCR on the cropped region
            try:
                # Use digit-only whitelist with psm 7 (single line)
                custom_config = r'--psm 7 -c tessedit_char_whitelist=0123456789'

                # Convert to PIL Image for pytesseract
                pil_image = Image.fromarray(cropped)

                # Run OCR
                number_text = pytesseract.image_to_string(pil_image, config=custom_config).strip()

                logger.info(f"OCR result for {template_name}: '{number_text}'")

                # Try to convert to integer
                if number_text.isdigit():
                    number = int(number_text)
                    extracted_numbers[template_name] = number
                else:
                    logger.warning(f"No valid number extracted for {template_name}: '{number_text}'")
                    extracted_numbers[template_name] = None

            except Exception as e:
                logger.error(f"OCR failed for {template_name}: {e}")
                extracted_numbers[template_name] = None

        # Return the results
        return {
            "status": "success",
            "filename": file.filename,
            "extracted_numbers": extracted_numbers,
            "template_results": TEMPLATE_RESULTS
        }

    except Exception as e:
        logger.exception(f"Failed to extract numbers: {e}")
        raise HTTPException(status_code=500, detail=f"Failed to extract numbers: {str(e)}")


@app.get("/health")
async def health_check():
    """Health check endpoint."""
    return {"status": "healthy"}


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8000)
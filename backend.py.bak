"""FastAPI backend for receiving screenshots from capture agents."""

from __future__ import annotations

import logging
from datetime import datetime
from pathlib import Path

from fastapi import FastAPI, File, HTTPException, UploadFile
from fastapi.responses import JSONResponse

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s"
)
logger = logging.getLogger(__name__)

# Create FastAPI app
app = FastAPI(title="Capture Backend", version="1.0.0")

# Storage directory for received screenshots
STORAGE_DIR = Path("captures")
STORAGE_DIR.mkdir(exist_ok=True)


@app.post("/ingest")
async def ingest_screenshot(file: UploadFile = File(...)):
    """Receive a screenshot from a capture agent and store it."""
    if not file.filename:
        raise HTTPException(status_code=400, detail="No filename provided")

    if not file.filename.lower().endswith(".png"):
        raise HTTPException(
            status_code=400,
            detail="Only PNG files are accepted"
        )

    try:
        # Read the uploaded file
        contents = await file.read()

        # Generate a unique filename based on timestamp
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        filename = f"{timestamp}.png"
        filepath = STORAGE_DIR / filename

        # Write the screenshot to disk
        filepath.write_bytes(contents)

        logger.info(
            f"📸 Received screenshot: {file.filename} ({len(contents):,} bytes) "
            f"-> stored as {filename}"
        )

        return {
            "status": "success",
            "filename": filename,
            "size_bytes": len(contents),
            "message": "Screenshot stored successfully",
        }

    except Exception as e:
        logger.exception(f"❌ Failed to process screenshot: {e}")
        raise HTTPException(
            status_code=500,
            detail=f"Failed to process screenshot: {str(e)}",
        )


@app.get("/health")
async def health_check():
    """Health check endpoint."""
    return {"status": "healthy", "service": "capture-backend"}


if __name__ == "__main__":
    import uvicorn

    logger.info("🚀 Starting capture backend server...")
    logger.info(f"📁 Storage directory: {STORAGE_DIR.absolute()}")
    # Bind to 0.0.0.0 to accept connections from other machines via Tailscale
    logger.info("🌐 Server will listen on http://0.0.0.0:8000")

    uvicorn.run(app, host="0.0.0.0", port=8000)
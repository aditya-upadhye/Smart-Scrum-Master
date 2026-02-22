from typing import List, Tuple, Dict, Optional
from fastapi import UploadFile, HTTPException
import io
from docx import Document
import webvtt

def parse_docx(contents: bytes) -> str:
    """
    Convert .docx bytes to a single string by concatenating non-empty paragraphs.
    """
    document = Document(io.BytesIO(contents))
    paragraphs = [p.text.strip() for p in document.paragraphs if p.text.strip()]
    return "\n".join(paragraphs)

def parse_vtt(contents: bytes) -> str:
    """
    Convert .vtt bytes to plain text by concatenating each caption’s text.
    """
    text_str = contents.decode("utf-8", errors="ignore")
    buffer = io.StringIO(text_str)
    captions = []
    for caption in webvtt.read_buffer(buffer):
        captions.append(caption.text.replace("\n", " ").strip())
    return " ".join(captions)

async def read_and_parse_files(files: List[UploadFile], logger) -> List:
    # Step A: Read all file bytes into memory, so the UploadFile streams won't close prematurely
    in_memory_files = []
    for upload_file in files:
        filename = upload_file.filename
        try:
            contents = await upload_file.read()  # Read once
            size_bytes = len(contents)
            logger.info(f"  • Read {size_bytes} bytes from upload: {filename}")
            in_memory_files.append((filename, contents))
        except Exception as e:
            logger.error(f"  ❌ Failed to read upload {filename}: {e}", exc_info=True)

    if not in_memory_files:
        logger.error("No files could be read into memory; aborting.")
        raise HTTPException(
            status_code=400,
            detail="No valid transcript files were uploaded or they could not be read."
        )
    
    # Step B: Parse each in-memory file into (filename, raw_text)
    processed_files = []
    for filename, contents in in_memory_files:
        logger.info(f"📁 Processing in-memory file: {filename}")
        ext = filename.lower().rsplit(".", 1)[-1]

        try:
            if ext == "docx":
                raw_text = parse_docx(contents)
            elif ext == "vtt":
                raw_text = parse_vtt(contents)
            else:
                logger.warning(f"⚠️ Unsupported extension '{ext}' for {filename}; skipping.")
                continue

            if not raw_text.strip():
                logger.warning(f"⚠️ Parsed text is empty for {filename}; skipping.")
                continue

            length_chars = len(raw_text)
            logger.info(f"  ✓ Parsed text from {filename} (length: {length_chars} chars)")
            processed_files.append((filename, raw_text))

        except Exception as e:
            logger.error(f"  ❌ Error parsing {filename}: {e}", exc_info=True)
            continue

    return processed_files

    
